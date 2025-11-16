-- Active: 1759438235881@@127.0.0.1@5432@prod

---- Ticker and Stock data creation script 

-- tmp table called dual 
SELECT nextval(pg_get_serial_sequence('companies', 'id')) AS next_id;
SELECT currval(pg_get_serial_sequence('companies', 'id')) AS current_id;


-- Force closing database connections for droppimg tables
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE datname = 'prod' AND pid <> pg_backend_pid();

--DROP DATABASE prod;


-- Companies table (S&P 500 tickers from Wikipedia) 
--delete from companies where symbol = 'MMM';);
delete from companies;
commit;
ALTER TABLE companies ALTER COLUMN id TYPE BIGINT;
CREATE TABLE IF NOT EXISTS companies (
    id BIGINT PRIMARY KEY,
    symbol VARCHAR(20),
    security VARCHAR(200),
    gics_sector VARCHAR(100),
    gics_sub_industry VARCHAR(100),
    headquarters_location VARCHAR(200),
    date_added DATE,
    cik BIGINT,
    founded VARCHAR(40),
    status_id INT DEFAULT 1 -- 1 for active, 0 for inactive
);

COMMENT ON TABLE companies IS 'Table to store stock ticker information from Wikipedia';


-- stock_per_day table to store historical stock data for each ticker per day  
--DROP TABLE stock_per_day;
DELETE FROM stock_per_day;
CREATE TABLE IF NOT EXISTS stock_per_day (
    id BIGINT PRIMARY KEY,
    company_id BIGINT REFERENCES companies(id) ON DELETE CASCADE,
    symbol VARCHAR(20),
    date DATE NOT NULL,
    open NUMERIC(10, 6),
    high NUMERIC(10, 6),
    low NUMERIC(10, 6),
    close NUMERIC(10, 6),
    volume BIGINT,
    adjclose NUMERIC(10, 6),
    dividends NUMERIC(10, 6),
    UNIQUE(company_id, date)
);

COMMENT ON TABLE stock_per_day IS 'Table to store historical stock data for each ticker per day';
COMMIT;

-- Stocks per min table relative year 
--DROP TABLE stock_per_min;
DELETE FROM stock_per_min;
CREATE TABLE IF NOT EXISTS stock_per_min (
    id BIGINT PRIMARY KEY,
    company_id BIGINT REFERENCES companies(id) ON DELETE CASCADE,
    symbol VARCHAR(20),
    date DATE NOT NULL,
    open NUMERIC(10, 6),
    high NUMERIC(10, 6),
    low NUMERIC(10, 6),
    close NUMERIC(10, 6),
    volume BIGINT,
    adjclose NUMERIC(10, 6),
    dividends NUMERIC(10, 6),
    UNIQUE(company_id, date)
);

COMMENT ON TABLE stock_per_min IS 'Table to store historical stock data for each ticker per minute';


select * from stock_per_day order by 1 desc;
select distinct date from stock_per_day where symbol = 'XYL' order by 1 desc;
select * from stock_per_min order by 1 asc;
select count(*) from stock_per_min;
select count(*) from stock_per_day;
select * from companies;
select count(*) from companies;


SELECT *
FROM stock_per_day
WHERE date BETWEEN '2024-01-01' AND '2025-01-01';

select current_date - 365;


select 
    c.id as company_id,
    c.symbol,
    c.security,
    max(d.date) as latest_date,
    max(m.date) as latest_min_date
from companies c
left join stock_per_day d on d.company_id = c.id
left join stock_per_min m on m.company_id = c.id
--where c.symbol = 'HUBB'
where d.date is not null 
group by c.id, c.symbol
order by c.id;

SELECT
    COUNT(*) antall 
FROM(
    select 
        c.id as company_id,
        c.symbol,
        max(s.date) as latest_date
    from companies c
    left join stock_per_day s on s.company_id = c.id
    group by c.id, c.symbol
    order by c.id)
    

-- Antall sektor i S%P 500 data 
with sector AS (
    SELECT DISTINCT gics_sector, symbol
    FROM companies
) 
select 
    DISTINCT
    s.*,
    COUNT(s.symbol) OVER (PARTITION BY s.gics_sector) AS sector_count
from sector s
ORDER BY s.gics_sector ASC, s.symbol ASC 
;
