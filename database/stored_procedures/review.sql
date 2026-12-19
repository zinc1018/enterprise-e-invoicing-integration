-- SQL Server reporting adapter. Deploy only in a dedicated demo database.
-- Requires OPENJSON (compatibility level 130+). Bind the API JSON array to @batch.
CREATE PROCEDURE dbo.ReadInvoiceControls
    @batch nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    IF ISNULL(ISJSON(@batch), 0) <> 1 OR LEFT(LTRIM(@batch), 1) <> '['
        THROW 51000, 'Expected a JSON array from the worklist.', 1;

    DECLARE @work TABLE (
        SourceRef nvarchar(48) PRIMARY KEY,
        BuyerCountry char(2) NOT NULL,
        ProfileRevision nvarchar(48) NOT NULL,
        Stage nvarchar(24) NOT NULL,
        Reason nvarchar(100),
        InvoiceNumber nvarchar(32),
        IssueDate date,
        Supplier nvarchar(32),
        Vendor nvarchar(32),
        Currency char(3),
        GrossMinor bigint,
        FinancialCheck varchar(12),
        CanonicalLines nvarchar(max)
    );

    INSERT @work
    SELECT SourceRef, BuyerCountry, ProfileRevision, Stage, Reason, InvoiceNumber, IssueDate, Supplier, Vendor,
           Currency, GrossMinor,
           CASE
             WHEN InvoiceNumber IS NULL THEN 'UNPARSED'
             WHEN 'FAIL' IN (LineCheck, NetCheck, VatCheck, GrossCheck) THEN 'FAIL'
             WHEN LineCheck='PASS' AND NetCheck='PASS'
              AND VatCheck='PASS' AND GrossCheck='PASS' THEN 'PASS'
             ELSE 'INCOMPLETE'
           END, CanonicalLines
    FROM OPENJSON(@batch) WITH (
        SourceRef nvarchar(48) '$.ref', BuyerCountry char(2) '$.country',
        ProfileRevision nvarchar(48) '$.profile', Stage nvarchar(24) '$.state',
        Reason nvarchar(100) '$.reason', InvoiceNumber nvarchar(32) '$.doc.number',
        IssueDate date '$.doc.issued', Supplier nvarchar(32) '$.doc.supplier',
        Vendor nvarchar(32) '$.vendor', Currency char(3) '$.doc.currency',
        GrossMinor bigint '$.doc.gross', LineCheck varchar(10) '$.checks.Lines',
        NetCheck varchar(10) '$.checks.Net', VatCheck varchar(10) '$.checks.VAT',
        GrossCheck varchar(10) '$.checks.Gross', CanonicalLines nvarchar(max) '$.doc.lines' AS JSON
    );

    SELECT SourceRef, BuyerCountry, ProfileRevision, InvoiceNumber, IssueDate, Supplier, Vendor, Currency, GrossMinor,
           FinancialCheck, Stage, Reason FROM @work ORDER BY SourceRef;

    SELECT w.SourceRef, l.LineRef, l.Units, l.PriceMinor, l.NetMinor, l.VatBasisPoints
    FROM @work AS w CROSS APPLY OPENJSON(w.CanonicalLines) WITH (
        LineRef nvarchar(32) '$.id', Units int '$.qty', PriceMinor bigint '$.unit',
        NetMinor bigint '$.net', VatBasisPoints int '$.rate'
    ) AS l ORDER BY w.SourceRef, l.LineRef;

    -- Aggregate only confirmed deliveries. Held duplicate candidates never inflate totals.
    SELECT BuyerCountry, Currency, COUNT(*) AS AcknowledgedDocuments,
           CONVERT(decimal(24,2), SUM(CONVERT(decimal(24,0), GrossMinor)) / 100.0) AS AcknowledgedGross
    FROM @work WHERE Stage='Acknowledged' AND FinancialCheck='PASS'
    GROUP BY BuyerCountry, Currency ORDER BY BuyerCountry, Currency;
END;
GO
