CREATE OR REPLACE TABLE igaming_fraud_project.bronze.players AS
SELECT * FROM read_files(
  '/Volumes/igaming_fraud_project/bronze/raw_parquet/players.parquet',
  format => 'parquet'
);

CREATE OR REPLACE TABLE igaming_fraud_project.bronze.sessions AS
SELECT * FROM read_files(
  '/Volumes/igaming_fraud_project/bronze/raw_parquet/sessions.parquet',
  format => 'parquet'
);

CREATE OR REPLACE TABLE igaming_fraud_project.bronze.events AS
SELECT * FROM read_files(
  '/Volumes/igaming_fraud_project/bronze/raw_parquet/events.parquet',
  format => 'parquet'
);

CREATE OR REPLACE TABLE igaming_fraud_project.bronze.sportsbook_bets AS
SELECT * FROM read_files(
  '/Volumes/igaming_fraud_project/bronze/raw_parquet/sportsbook_bets.parquet',
  format => 'parquet'
);

CREATE OR REPLACE TABLE igaming_fraud_project.bronze.casino_rounds AS
SELECT * FROM read_files(
  '/Volumes/igaming_fraud_project/bronze/raw_parquet/casino_rounds.parquet',
  format => 'parquet'
);

CREATE OR REPLACE TABLE igaming_fraud_project.bronze.transactions AS
SELECT * FROM read_files(
  '/Volumes/igaming_fraud_project/bronze/raw_parquet/transactions.parquet',
  format => 'parquet'
);

SELECT 'players' AS table_name, COUNT(*) AS row_count FROM igaming_fraud_project.bronze.players
UNION ALL
SELECT 'sessions', COUNT(*) FROM igaming_fraud_project.bronze.sessions
UNION ALL
SELECT 'events', COUNT(*) FROM igaming_fraud_project.bronze.events
UNION ALL
SELECT 'sportsbook_bets', COUNT(*) FROM igaming_fraud_project.bronze.sportsbook_bets
UNION ALL
SELECT 'casino_rounds', COUNT(*) FROM igaming_fraud_project.bronze.casino_rounds
UNION ALL
SELECT 'transactions', COUNT(*) FROM igaming_fraud_project.bronze.transactions;