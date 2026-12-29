"""Finds index companies in a headline. A doubtful name is left out: a wrong company is worse than none."""
import re

# Names the press uses. An empty list means the full name is the only safe one.
SHORT_NAMES = {
    "ABB": ["ABB India"], "ADANIPORTS": ["Adani Ports"], "AMBUJACEM": ["Ambuja Cements", "Ambuja Cement"],
    "APOLLOHOSP": ["Apollo Hospitals"], "DMART": ["DMart", "Avenue Supermarts"],
    "BSE": ["BSE Ltd", "BSE Limited", "BSE shares", "BSE share price", "BSE stock"], "BAJFINANCE": ["Bajaj Finance"],
    "BEL": ["BEL", "Bharat Electronics"], "BPCL": ["BPCL", "Bharat Petroleum"],
    "BHARTIARTL": ["Bharti Airtel", "Airtel"], "BOSCHLTD": ["Bosch"], "BRITANNIA": ["Britannia"],
    "CGPOWER": ["CG Power"], "CHOLAFIN": ["Cholamandalam Investment", "Chola Finance"], "CIPLA": ["Cipla"],
    "CUMMINSIND": ["Cummins India"], "DIVISLAB": ["Divi's Lab", "Divi's Laboratories", "Divi's Labs"],
    "DRREDDY": ["Dr Reddy's", "Dr. Reddy's", "Dr Reddy"], "EICHERMOT": ["Eicher Motors", "Royal Enfield"],
    "ETERNAL": ["Eternal", "Zomato", "Blinkit"], "GAIL": ["GAIL"], "GODREJCP": ["Godrej Consumer", "GCPL"],
    "GRASIM": ["Grasim"], "HCLTECH": ["HCLTech", "HCL Tech", "HCL Technologies"], "HDFCAMC": ["HDFC AMC"],
    "HDFCLIFE": ["HDFC Life"], "HINDALCO": ["Hindalco"], "HAL": ["HAL", "Hindustan Aeronautics"],
    "HINDUNILVR": ["HUL", "Hindustan Unilever"], "POWERINDIA": ["Hitachi Energy"],
    "HYUNDAI": ["Hyundai Motor India", "Hyundai India"], "ITC": ["ITC"],
    "IOC": ["Indian Oil", "IndianOil", "IOCL"], "IRFC": ["IRFC"], "INFY": ["Infosys"],
    "INDIGO": ["IndiGo", "InterGlobe Aviation"], "JIOFIN": ["Jio Financial", "Jio Fin"],
    "KOTAKBANK": ["Kotak Mahindra Bank", "Kotak Bank"], "LTM": ["LTIMindtree", "LTM Ltd"],
    "LT": ["L&T", "Larsen & Toubro", "Larsen and Toubro"], "M&M": ["M&M", "Mahindra & Mahindra", "Mahindra and Mahindra"],
    "MARUTI": ["Maruti", "Maruti Suzuki"], "MAXHEALTH": ["Max Healthcare"],
    "MAZDOCK": ["Mazagon Dock", "Mazagaon Dock"], "MUTHOOTFIN": ["Muthoot Finance"],
    "NESTLEIND": ["Nestle India", "Nestlé India"], "ONGC": ["ONGC"], "PIDILITIND": ["Pidilite"],
    "POLYCAB": ["Polycab"], "PFC": ["PFC", "Power Finance Corp"], "POWERGRID": ["Power Grid", "PowerGrid"],
    "PNB": ["PNB", "Punjab National Bank"], "RELIANCE": ["Reliance Industries", "RIL"],
    "SBILIFE": ["SBI Life"], "MOTHERSON": ["Samvardhana Motherson"], "ENRIN": ["Siemens Energy India"],
    "SIEMENS": ["Siemens Ltd", "Siemens India"], "SOLARINDS": ["Solar Industries"],
    "SBIN": ["SBI", "State Bank of India"], "SUNPHARMA": ["Sun Pharma"], "TVSMOTOR": ["TVS Motor"],
    "TCS": ["TCS", "Tata Consultancy Services"], "TATACONSUM": ["Tata Consumer"], "TMCV": ["Tata Motors CV"],
    "TMPV": ["Tata Motors Passenger Vehicles", "Tata Motors PV", "TMPV"], "TITAN": ["Titan"],
    "TORNTPHARM": ["Torrent Pharma"], "TRENT": ["Trent"], "ULTRACEMCO": ["UltraTech", "UltraTech Cement"],
    "VBL": ["Varun Beverages"], "VAML": ["Vedanta Aluminium"], "VEDL": ["Vedanta"], "IDEA": ["Vodafone Idea", "Vi shares"],
    "ZYDUSLIFE": ["Zydus Life", "Zydus Lifesciences"], "TECHM": ["Tech Mahindra"], "TATAPOWER": ["Tata Power"],
    "BAJAJHLDNG": ["Bajaj Holdings"], "SHRIRAMFIN": ["Shriram Finance"], "JINDALSTEL": ["Jindal Steel"], "RVNL": ["RVNL"],
}
# Other companies and bodies whose names begin with, or contain, one of the names above.
OTHERS = """(?:Reserve|Exim|Export-Import|Development) Bank of India|Cyient DLM|ITC Hotels|PNB Housing|PNB MetLife|PNB Gilts|SBI Cards?|SBI Research|SBI Funds|SBI Mutual|SBI MF
|SBI Securities|SBI Caps?|SBI General|Siemens Healthineers|NTPC Green|Bosch Home|L&T Finance|L&T Tech\\w*|Trent Boult
|Vedanta Power|Vedanta Oil|Vedanta Iron|Vedanta Steel|Vedanta Resources|Wipro Consumer|Titan Biotech|Titan Company of
|Tata Power Renewable|GAIL Gas|TCS rates?|TCS on|ITC claims?|ITC refunds?|Coal India arm|Mahindra Finance
|HAL Laboratory|Bajaj Finance FD|ONGC Videsh|Jindal Steel Works""".replace("\n", "")
SUFFIX = re.compile(r"(?:\s+(?:Ltd\.?|Limited|Co\.|\(India\)))+$")


def finder(index):
    """index: a table with Company and Symbol columns. Returns find(headline) -> symbols."""
    names = {}
    for company, symbol in zip(index["Company"], index["Symbol"]):
        ticker = symbol.removesuffix(".NS")
        for name in [SUFFIX.sub("", company)] if ticker not in SHORT_NAMES else SHORT_NAMES[ticker]:
            names[name] = symbol
        if ticker not in ("BSE", "VEDL", "TMCV", "SIEMENS", "ENRIN"):  # their full names are unclear
            names.setdefault(SUFFIX.sub("", company), symbol)
    # Longest first, so "Vedanta Aluminium" is not read as "Vedanta". Capitals matter.
    choices = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    pattern = re.compile(rf"(?<![\w&])(?:(?P<other>{OTHERS})|(?P<name>{choices}))(?![\w&])")

    def find(headline: str) -> list[str]:
        text = headline.replace("’", "'")
        return list(dict.fromkeys(names[m["name"]] for m in pattern.finditer(text) if m["name"]))
    return find
