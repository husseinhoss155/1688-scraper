from scraper_1688 import search, save, load_keywords

# 1) simplest: one keyword -> Excel
offers = search("Household appliances", pages=5)
save(offers, "household_appliances.xlsx")

# 2) many keywords from a file, cheap low-MOQ items only
offers = search(load_keywords("keywords.txt"), pages=10, max_price=5, max_moq=100)
save(offers, "cheap_offers.csv")

# 3) behind a proxy, faster
# offers = search("phone case", proxy="http://user:pass@host:port", workers=10)
