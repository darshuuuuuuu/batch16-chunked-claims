# ######################################################################
# #  Program     : generate_sample_claims.py                           #
# #  Task        : Batch 16 - Python Task 8                            #
# #  Purpose     : Create 250,000 mock prescription claims             #
# #  Author      : Darshana.K                                          #
# #  Mentor      : MadhanPrasad Mathivanan                             #
# #  Date        : 23-12-2026                                          #
# #  Input       : None (random seed 42)                               #
# #  Output      : data/incoming/wholesaler_claims_250k.csv            #
# #  Run         : python src/generate_sample_claims.py                #
# ######################################################################

# PSEUDOCODE
#   1. Import libraries and define row count, output path and prices
#   2. Make a territory with mixed case and spaces (about 1% invalid)
#   3. Make a rebate (about 5% blank, 1% above 25)
#   4. Set up logging, fix the random seed and create the folder
#   5. Open the CSV file and write the header row
#   6. For claim 1 to 250,000: pick drug, quantity, date and write row
#   7. Log how many rows were written

# ==================== SECTION 1: IMPORTS ==============================
import csv                                # write CSV files
import logging                            # log messages instead of print
import random                             # generate random values
from datetime import date, timedelta      # build claim dates
from pathlib import Path                  # handle file paths

# ==================== SECTION 2: CONSTANTS ============================
TOTAL_ROWS = 250_000                      # number of claims to create
ROOT = Path(__file__).resolve().parents[1]  # project root folder
OUTPUT = ROOT / "data" / "incoming" / "wholesaler_claims_250k.csv"  # output file
# Immunology and Neurology price bands are assumed (not in the spec)
PRICES = {                                # price band per drug, in USD
    "DRG-ONC-01": (450.0, 1200.0),        # oncology
    "DRG-IMM-02": (200.0, 600.0),         # immunology
    "DRG-CRD-03": (45.0, 120.0),          # cardiology
    "DRG-NEU-04": (100.0, 350.0),         # neurology
    "DRG-ONC-05": (450.0, 1200.0),        # oncology
}                                         # end of price table
TERRITORIES = ["NORTH", "SOUTH", "EAST", "WEST"]  # valid territories


# ==================== SECTION 3: MESSY TERRITORY ======================
def messy_territory() -> str:             # returns one territory value
    if random.random() < 0.01:            # about 1% of rows
        return "UNKNOWN_ZONE"             # invalid territory
    name = random.choice(TERRITORIES)     # pick a valid territory
    name = random.choice([name, name.lower(), name.title()])  # vary the case
    return random.choice([name, f" {name} ", f"{name}  "])    # vary the spaces


# ==================== SECTION 4: REBATE ===============================
def rebate() -> object:                   # returns a number or blank
    roll = random.random()                # random number from 0 to 1
    if roll < 0.05:                       # about 5% of rows
        return ""                         # blank rebate
    if roll < 0.06:                       # next 1% of rows
        return round(random.uniform(25.1, 40.0), 2)  # out of range
    return round(random.uniform(0.0, 20.0), 2)       # normal rebate


# ==================== SECTION 5: MAIN =================================
def main() -> None:                       # program entry function
    logging.basicConfig(                  # configure logging
        level=logging.INFO,               # show INFO and above
        format="%(asctime)s | %(levelname)s | %(message)s",  # log layout
    )                                     # end of logging setup
    random.seed(42)                       # same data on every run
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)  # create the folder
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:  # open file
        writer = csv.writer(handle)       # create the CSV writer
        writer.writerow([                 # write the header row
            "claim_id", "drug_code", "territory", "vials_qty",  # first columns
            "unit_price_usd", "rebate_pct", "claim_date",       # last columns
        ])                                # end of header
        for number in range(1, TOTAL_ROWS + 1):     # loop over all claims
            drug = random.choice(list(PRICES))      # pick a drug
            if random.random() < 0.01:              # about 1% of rows
                qty = random.choice([0, -2])        # invalid quantity
            else:                                   # all other rows
                qty = random.randint(1, 20)         # valid quantity
            days = random.randint(0, 364)           # day offset in 2026
            claim_date = date(2026, 1, 1) + timedelta(days=days)  # claim date
            price = random.uniform(*PRICES[drug])   # price within the band
            writer.writerow([                       # write one claim
                f"CLM-{number:06d}", drug,          # claim ID and drug
                messy_territory(), qty,             # territory and quantity
                f"{price:.2f}", rebate(),           # price and rebate
                claim_date.isoformat(),             # date as YYYY-MM-DD
            ])                                      # end of row
    logging.info("Wrote %d rows to %s", TOTAL_ROWS, OUTPUT)  # confirm


# ==================== SECTION 6: RUN ==================================
if __name__ == "__main__":                # only when run directly
    main()                                # start the program