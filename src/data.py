#%%
# Fetching S&P 500 stock data and saving to postgreSQL database
import pandas as pd
import numpy as np
import seaborn as sns
import matplotlib.pyplot as plt

import requests as req
from bs4 import BeautifulSoup as bs
from yahooquery import Ticker as tk
import psycopg2 as psy
from io import StringIO
import time 

import numpy as np
from psycopg2.extensions import register_adapter, AsIs
register_adapter(np.int64, AsIs)


# Function to fetch S&P 500 tickers
def fetch_sp500_tickers():
    URL = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
    HEADERS = {
        'User-Agent': 'MyTickerScraper/1.0 (test@example.com)',
        'Accept-Language': 'en-US,en;q=0.9',
    }

    html = req.get(URL + '?action=render', headers=HEADERS, timeout=20).text
    df = pd.read_html(StringIO(html))[0]
    tickers = df['Symbol'].tolist()
    df['Symbol'] = [ticker.replace('.', '-') for ticker in tickers]  # Yahoo Finance uses '-' instead of '.'

    return df

# Function to fetch stock data
def fetch_stock_data(tickers, start_date, end_date):
    '''
    Fetch stock data for a given ticker and date range.
    '''
    stocks = []
    # Convert dates to datetime
    start_date = pd.to_datetime(start_date)
    end_date = pd.to_datetime(end_date)
    
    try:
        print(f'Fetching stock data {len(tickers)}...')
        for t, s in zip(range(len(tickers)), range(len(start_date))):
            try:
                print(f'{t} - Constructing datafram with {tickers[t]} with latest update {start_date[s]}...')

                stock_data = tk(tickers[t]).history(
                    start=start_date[s].strftime('%Y-%m-%d'), 
                    end=end_date.strftime('%Y-%m-%d'), 
                    interval='1d'
                )
                
                if not stock_data.empty:
                    stock_data = stock_data.sort_values(by='date', ascending=False).reset_index()

                    # Check 'date' column is datetime and has data before using .dt accessor
                    if 'date' in stock_data.columns:
                        stock_data['date'] = pd.to_datetime(stock_data['date'])
                        if stock_data['date'].dt.tz is not None:
                            stock_data['date'] = stock_data['date'].dt.tz_localize(None)
                    
                    stocks.append(stock_data)
                
                time.sleep(1)  # To avoid hitting rate limits
            
            except Exception as e:
                print(f'Error fetching data for {tickers[t]}: {e}')
                continue  # Skip this ticker and continue with others

        if stocks:  # Only concatenate if we have data
            stock_data = pd.concat(stocks, ignore_index=True)
            return stock_data
        else:
            return pd.DataFrame()  # Return empty DataFrame if no data
            
    except Exception as e:
        print(f'Error in fetch_stock_data: {e}')
        return pd.DataFrame()  # Return empty DataFrame on error

# Function with creates unique ids
def generate_id():
    time.sleep(0.001)  # Ensure a slight delay to avoid collisions
    return int(pd.Timestamp.now().strftime('%Y%m%d%H%M%S%f')[:17])

if __name__ == '__main__':
    print('Fetching S&P 500 tickers, stock data and updating to postgresql...')

    start_time = time.time()

    # Connect to PostgreSQL database
    conn = psy.connect(database='prod', host='localhost', port='5432')
    
    #=====================================================
    # Fetching and updating new tickers to companies table
    #=====================================================

    print('Fetching S&P 500 tickers...')

    # Get existing tickers from the database    
    cur = conn.cursor()
    cur.execute('SELECT symbol FROM companies;')
    existing_tickers = {row[0] for row in cur.fetchall()}
    cur.close()
    companies = fetch_sp500_tickers()
    companies_check = companies[~companies['Symbol'].isin(existing_tickers)]
    companies_check = companies_check.to_dict(orient='records')

    today_timestamp = pd.Timestamp.today()
    today = today_timestamp.strftime('%Y-%m-%d')

    if not companies_check:
        print('No new tickers to add.')
        end_time_ticker = time.time()
        print(f'Time taken to check tickers: {end_time_ticker - start_time:.2f} seconds')
        print('Done.')
    else: 
        try:
            print(f'Found {len(companies_check)} new tickers to add.')

            # Fetch S&P 500 tickers and store in a postreSQL database table called tickers

            cur = conn.cursor()
            for i in range(0, len(companies)):
                cur.execute('INSERT INTO companies (id, symbol, security, GICS_Sector, GICS_Sub_Industry, ' \
                'Headquarters_Location, Date_added, CIK, Founded) ' \
                'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING;',
                            (generate_id(), companies['Symbol'][i], companies['Security'][i],
                            companies['GICS Sector'][i], companies['GICS Sub-Industry'][i],
                            companies['Headquarters Location'][i], companies['Date added'][i],
                            companies['CIK'][i], companies['Founded'][i]))

            # Commit all changes 
            conn.commit()
            cur.close()
            end_time_ticker = time.time()
            print('Companies/tickers saved to PostgreSQL database in.')
            print(f'Time taken to update tickers/companies: {end_time_ticker - start_time:.2f} seconds')
        
        except Exception as e:
            print(f'Error inserting tickers: {e}')
            conn.close()
            exit(1)


    #========================================================================================
    # Fetching and updating the stock data table with new prices for new and existing tickers
    #========================================================================================

    print('Fetching stock data for all tickers...')

    try:
        # Fetch stock data for all tickers with regard to latest update date and store in a postreSQL database table called stock_data
        cur = conn.cursor()
        latest_update_date = cur.execute('''
            select 
                c.id as company_id,
                c.symbol as latest_symbols,
                max(d.date) as latest_date
            from companies c
            left join stock_per_day d on d.company_id = c.id
            group by c.id, c.symbol
            order by c.id;''')
        latest_update_date = pd.DataFrame(cur.fetchall(), columns=['company_id', 'latest_symbols', 'latest_date'])

        # Checking and updating the max date for tickers 
        for i in range(len(latest_update_date)):
            if pd.isna(latest_update_date['latest_date'].iloc[i]):
                latest_update_date.at[i, 'new_max_date'] = (pd.Timestamp.today() - pd.DateOffset(years=10)).strftime('%Y-%m-%d')
            elif latest_update_date['latest_date'].iloc[i] == today:
                pass
            else:
                # Add one day to the latest update date to avoid duplicate entries
                latest_update_date.at[i, 'new_max_date'] = (latest_update_date['latest_date'].iloc[i] + pd.DateOffset(days=1)).strftime('%Y-%m-%d')


        symbols_to_update = latest_update_date['latest_symbols'].tolist()
        max_dates = pd.to_datetime(latest_update_date['new_max_date'].tolist()).strftime('%Y-%m-%d')

        df = fetch_stock_data(symbols_to_update, max_dates, today)
        if df.empty:
            print("No stock data was retrieved")
            conn.close()
            exit(1)

        # Change the date column to datetime format
        df['date'] = pd.to_datetime(df['date'])

        # Merge (inner join) companies id with stock data 
        df = df.merge(latest_update_date[['company_id', 'latest_symbols']], left_on='symbol', right_on='latest_symbols', how='inner')
        df.drop(columns=['latest_symbols'], inplace=True)

        # Check if dividends column exists, if not create it with null values
        if 'dividends' not in df.columns:
            df['dividends'] = np.nan

        # Inserted stock per day table in the database
        for row in range(0, len(df)):
            cur.execute('''
                INSERT INTO stock_per_day (id, company_id, symbol, date, open, high, low, close, volume, adjclose, dividends)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING;
            ''', (generate_id(), df['company_id'][row], df['symbol'][row], df['date'][row], round(float(df['open'][row]), 6),
                round(float(df['high'][row]), 6), round(float(df['low'][row]), 6), round(float(df['close'][row]), 6), 
                int(df['volume'][row]), round(float(df['adjclose'][row]), 6), round(float(df['dividends'][row]), 6)))
            conn.commit()
        cur.close()

        end_time_stock_per_day = time.time()
        print('Stock per day table saved to PostgreSQL database.')
        print(f'Time taken to update stock data per day: {end_time_stock_per_day - end_time_ticker:.2f} seconds')

        # Inserted stock per minute table in the database

        print('Fetching stock data per minute for all tickers...Coming soon...')

        # Retrive the months 

        #tickers = Ticker('fb aapl nflx', asynchronous=True)

        #df = tickers.history(period='1mo', interval='1m')

        conn.close()
        end_time_stock_per_min = time.time()
        end_time = time.time()
        print('Stock data per minute saved to PostgreSQL database in.')
        print(f'Time taken for stock per minute: {end_time_stock_per_min - end_time_stock_per_day:.2f} seconds')
        print(f'Total time taken: {end_time - start_time:.2f} seconds')
        print('Done.')
    
    except Exception as e:
        print(f'Error inserting stock data: {e}')
        conn.close()
        exit(1)

 # %%
