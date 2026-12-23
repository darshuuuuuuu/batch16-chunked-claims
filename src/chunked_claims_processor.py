# ######################################################################
# #  Program     : chunked_claims_processor.py                         #
# #  Task        : Batch 16 - Python Task 8                            #
# #  Purpose     : Process a large claims file in chunks, quarantine   #
# #                bad rows and load a territory summary to the DB     #
# #  Author      : Darshana.K                                          #
# #  Mentor      : MadhanPrasad Mathivanan                             #
# #  Date        : 23-12-2026                                          #
# #  Input       : data/incoming/wholesaler_claims_250k.csv,           #
# #                config/settings.ini                                 #
# #  Output      : stg_claims_territory_summary table,                 #
# #                output/quarantined_claims.csv,                      #
# #                logs/chunked_processor.log                          #
# #  Run         : python src/chunked_claims_processor.py              #
# ######################################################################

# PSEUDOCODE
#   1. Read settings.ini (use defaults for missing keys)
#   2. Create folders and set up logging to screen and file
#   3. Connect to PostgreSQL (else SQLite) and create the table
#   4. Delete the old quarantine file
#   5. Start the memory tracker and timer
#   6. For each chunk of 10,000 rows:
#        a. Clean territory, drug code and numbers
#        b. Give each bad row one rejection reason
#        c. Append bad rows to the quarantine file
#        d. Calculate sales for good rows and add to running totals
#        e. Log the chunk counts
#   7. Round totals, empty the table and insert the summary
#   8. Check row balance and log time and peak memory

# ==================== SECTION 1: IMPORTS ==============================
import configparser                       # read the INI file
import logging                            # log messages
import sys                                # screen output stream
import time                               # measure run time
import tracemalloc                        # measure memory
from pathlib import Path                  # handle file paths

import pandas as pd                       # read and process data
from sqlalchemy import create_engine, text            # database tools
from sqlalchemy.engine import URL                     # safe database URL
from sqlalchemy.exc import OperationalError           # connection error

# ==================== SECTION 2: CONSTANTS ============================
ROOT = Path(__file__).resolve().parents[1]            # project root folder
CONFIG_FILE = ROOT / "config" / "settings.ini"        # settings location


# ==================== SECTION 3: CONFIGURATION ========================
def load_config() -> configparser.ConfigParser:       # read settings
    config = configparser.ConfigParser()              # create the parser
    config.read(CONFIG_FILE)                          # load the INI file
    return config                                     # send settings back


# ==================== SECTION 4: LOGGING ==============================
def setup_logging(log_file: Path) -> None:            # configure logging
    logging.basicConfig(                              # start setup
        level=logging.INFO,                           # INFO and above
        format="%(asctime)s | %(levelname)s | %(message)s",  # layout
        handlers=[                                    # two destinations
            logging.StreamHandler(sys.stdout),        # screen
            logging.FileHandler(log_file, encoding="utf-8"),  # log file
        ],                                            # end of handlers
    )                                                 # end of setup


# ==================== SECTION 5: DATABASE =============================
def get_engine(config: configparser.ConfigParser):    # connect to database
    url = URL.create(                                 # build the URL
        "postgresql+psycopg2",                        # driver
        username=config.get("database", "user", fallback="pharma_admin"),  # user
        password=config.get("database", "password", fallback=""),          # password
        host=config.get("database", "host", fallback="localhost"),         # host
        port=config.getint("database", "port", fallback=5432),             # port
        database=config.get("database", "dbname", fallback="pharma_ops_db"),  # DB
    )                                                 # end of URL
    try:                                              # try PostgreSQL
        engine = create_engine(url)                   # create the engine
        with engine.connect():                        # test the connection
            logging.info("Connected to PostgreSQL")   # report success
    except OperationalError as error:                 # connection failed
        logging.warning("PostgreSQL unavailable, using SQLite: %s", error)  # note
        (ROOT / "data").mkdir(exist_ok=True)          # ensure data folder
        engine = create_engine(f"sqlite:///{ROOT / 'data' / 'pharma_ops.db'}")  # fallback
    return engine                                     # send engine back


def create_table(engine, sql_file: Path) -> None:     # create summary table
    with engine.begin() as conn:                      # open a transaction
        conn.execute(text(sql_file.read_text(encoding="utf-8-sig")))  # run SQL


# ==================== SECTION 6: CHUNK GENERATOR ======================
def stream_claims_chunks(csv_path: Path, chunk_size: int):  # generator
    with pd.read_csv(csv_path, chunksize=chunk_size) as reader:  # open in chunks
        for chunk_index, chunk_df in enumerate(reader, start=1):  # number them
            yield chunk_index, chunk_df               # hand over one chunk


# ==================== SECTION 7: CLEAN AND VALIDATE ===================
def clean_and_validate(df, valid_territories: set, max_rebate: float):  # one chunk
    for column in ("territory", "drug_code"):         # two text columns
        df[column] = df[column].fillna("").str.strip().str.upper()  # tidy text
    df["rebate_pct"] = df["rebate_pct"].fillna(0.0).astype(float)   # blank to 0
    df["vials_qty"] = df["vials_qty"].astype(int)     # integer quantity
    df["unit_price_usd"] = df["unit_price_usd"].astype(float)       # decimal price
    df["rejection_reason"] = ""                       # empty means valid
    rules = [                                         # rules in priority order
        (df["vials_qty"] <= 0, "INVALID_QTY"),        # bad quantity
        ((df["rebate_pct"] < 0) | (df["rebate_pct"] > max_rebate),  # bad rebate
         "REBATE_OUT_OF_RANGE"),                      # rebate reason
        (~df["territory"].isin(valid_territories), "INVALID_TERRITORY"),  # territory
    ]                                                 # end of rules
    for failed, reason in rules:                      # apply each rule
        df.loc[failed & (df["rejection_reason"] == ""), "rejection_reason"] = reason  # first wins
    is_valid = df["rejection_reason"] == ""           # flag good rows
    good = df[is_valid].drop(columns="rejection_reason")  # valid rows
    bad = df[~is_valid]                               # rejected rows
    return good, bad                                  # send both back


# ==================== SECTION 8: AGGREGATION ==========================
def summarize(good: pd.DataFrame) -> pd.DataFrame:    # totals for one chunk
    gross = good["vials_qty"] * good["unit_price_usd"]            # gross sales
    net = gross * (1 - good["rebate_pct"] / 100.0)                # net sales
    good = good.assign(gross_sales_usd=gross, net_sales_usd=net)  # add columns
    return good.groupby(["territory", "drug_code"]).agg(          # group rows
        claim_count=("claim_id", "count"),            # number of claims
        total_vials=("vials_qty", "sum"),             # number of vials
        gross_sales_usd=("gross_sales_usd", "sum"),   # gross total
        net_sales_usd=("net_sales_usd", "sum"),       # net total
    )                                                 # end of grouping


# ==================== SECTION 9: DATABASE LOAD ========================
def load_summary(engine, summary: pd.DataFrame) -> None:  # save totals
    clear = "TRUNCATE TABLE" if engine.dialect.name == "postgresql" else "DELETE FROM"  # SQL
    with engine.begin() as conn:                      # all or nothing
        conn.execute(text(f"{clear} stg_claims_territory_summary"))  # empty table
        summary.to_sql("stg_claims_territory_summary", conn,  # insert rows
                       if_exists="append", index=False)       # keep the table


# ==================== SECTION 10: MAIN PIPELINE =======================
def main() -> None:                                   # run all steps
    config = load_config()                            # read settings

    def path_of(key: str, default: str) -> Path:      # full path helper
        return ROOT / config.get("paths", key, fallback=default)  # join paths

    input_csv = path_of("input_csv", "data/incoming/wholesaler_claims_250k.csv")  # input
    quarantine = path_of("quarantine_csv", "output/quarantined_claims.csv")  # rejects
    sql_file = path_of("sql_init_file", "sql/create_claims_summary_table.sql")  # SQL
    log_file = path_of("log_file", "logs/chunked_processor.log")  # log
    chunk_size = config.getint("processing", "chunk_size", fallback=10000)  # batch size
    max_rebate = config.getfloat("processing", "max_rebate_pct", fallback=25.0)  # limit
    names = config.get("processing", "valid_territories",         # territory text
                       fallback="NORTH,SOUTH,EAST,WEST")          # default list
    valid_territories = {n.strip().upper() for n in names.split(",")}  # make a set

    for folder in (quarantine.parent, log_file.parent, input_csv.parent):  # folders
        folder.mkdir(parents=True, exist_ok=True)     # create if missing
    setup_logging(log_file)                           # start logging
    engine = get_engine(config)                       # connect
    create_table(engine, sql_file)                    # ensure table exists
    quarantine.unlink(missing_ok=True)                # remove old rejects

    tracemalloc.start()                               # start memory tracking
    start = time.perf_counter()                       # start timer
    with input_csv.open(encoding="utf-8") as handle:  # open to count lines
        data_rows = sum(1 for _ in handle) - 1        # exclude the header
    total_chunks = -(-data_rows // chunk_size)        # round up

    summary = None                                    # running totals
    total_rows = total_valid = total_bad = 0          # row counters
    write_header = True                               # header only once

    for index, chunk in stream_claims_chunks(input_csv, chunk_size):  # each chunk
        rows = len(chunk)                             # rows in chunk
        good, bad = clean_and_validate(chunk, valid_territories, max_rebate)  # check
        if not bad.empty:                             # any rejects
            bad.to_csv(quarantine, mode="a", header=write_header, index=False)  # append
            write_header = False                      # header is done
        part = summarize(good)                        # chunk totals
        summary = part if summary is None else summary.add(part, fill_value=0)  # merge
        total_rows += rows                            # count all rows
        total_valid += len(good)                      # count good rows
        total_bad += len(bad)                         # count bad rows
        logging.info("Chunk %d/%d | rows=%d | valid=%d | quarantined=%d",  # progress
                     index, total_chunks, rows, len(good), len(bad))       # values

    if summary is None:                               # file had no rows
        logging.error("No data rows found")           # report it
        return                                        # stop here
    summary = summary.reset_index()                   # keys back to columns
    counts = ["claim_count", "total_vials"]           # whole-number columns
    summary[counts] = summary[counts].astype(int)     # make integers
    money = ["gross_sales_usd", "net_sales_usd"]      # money columns
    summary[money] = summary[money].round(2)          # two decimals
    load_summary(engine, summary)                     # save to database
    logging.info("Loaded %d summary rows", len(summary))  # confirm load

    balanced = (total_rows == total_valid + total_bad  # source check
                and summary["claim_count"].sum() == total_valid)  # summary check
    logging.info("Status: %s | Total: %d | Valid: %d | Quarantined: %d",  # audit
                 "BALANCED" if balanced else "UNBALANCED",        # result
                 total_rows, total_valid, total_bad)              # counts
    elapsed = time.perf_counter() - start             # run time
    peak_mb = tracemalloc.get_traced_memory()[1] / (1024 * 1024)  # peak memory
    tracemalloc.stop()                                # stop tracking
    logging.info("Execution Time: %.2f seconds", elapsed)         # show time
    logging.info("Peak Memory Usage: %.2f MB", peak_mb)           # show memory


# ==================== SECTION 11: RUN =================================
if __name__ == "__main__":                            # only when run directly
    main()                                            # start the pipeline