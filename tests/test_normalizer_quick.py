"""Quick test for normalizer module"""
import sys
sys.path.insert(0, r'D:\BaiduNetdiskDownload\crossborder')

from core.acquisition.normalizer import (
    parse_price_range, parse_sales, parse_weight,
    clean_title, convert_currency, get_exchange_rate,
)

# --- Price ---
r1 = parse_price_range('CNY20-CNY35')
assert r1 == (20.0, 35.0, 'CNY'), f"price 1: {r1}"

r2 = parse_price_range('USD9.99-USD19.99')
assert r2 == (9.99, 19.99, 'USD'), f"price 2: {r2}"

r3 = parse_price_range('68')
assert r3 == (68.0, 68.0, 'CNY'), f"price 3: {r3}"

r4 = parse_price_range('')
assert r4 == (0.0, 0.0, 'CNY'), f"price 4: {r4}"

print("  OK: parse_price_range")

# --- Sales ---
assert parse_sales('1289') == 1289
assert parse_sales('2000+') == 2000
assert parse_sales('1,500') == 1500
assert parse_sales(None) is None
assert parse_sales('') is None
print("  OK: parse_sales")

# --- Weight ---
assert parse_weight('45g') == 45.0
assert parse_weight('0.5kg') == 500.0
assert parse_weight(None) is None
print("  OK: parse_weight")

# --- Title ---
assert clean_title('  Hello  World!  ') == 'Hello World!'
assert clean_title('') == ''
print("  OK: clean_title")

# --- Currency ---
assert convert_currency(100, 'CNY', 'USD') == 14.0
assert get_exchange_rate('USD', 'CNY') == 7.15
assert get_exchange_rate('CNY', 'CNY') == 1.0
print("  OK: convert_currency")

print("P1.2: All normalizer tests passed")
