# Receipt Scanner Evaluation Results (10 Bill Categories)

| Bill Type | FX | Merchant | Date | Grand Total | Total Tax | Items |
|---|---|---|---|---:|---:|---:|
| Restaurant | clean | SPICE GARDEN Veg  Restaurant | 2025-12-12 | 419.0 | 63.9 | 4/4 |
| Supermarket | skew | DMART SUPERMARKET | 2025-11-05 | 567.0 | 27.0 | 2/2 |
| Pharmacy | stamp | APOLLO PHARMACY | 2025-10-19 | 201.6 | 21.6 | 2/2 |
| Fuel | blur | INDIAN OIL PETROL | 2025-12-02 | 0.0 | 0 | 1/1 |
| Electronics | clean | CROMA RETAIL | 2025-07-01 | 180.0 | 180.0 | 1/1 |
| Clothing | shadow | ZUDIO APPAREL | 2025-08-14 | 0.0 | 0 | 2/2 |
| Electricity Bill | clean | BESCOM POWER | 2025-09-20 | 850.0 | 0 | 1/1 |
| Mobile Recharge | clean | JIO PREPAID | 2025-11-25 | 299.0 | 0 | 1/1 |
| E-Commerce | clean | AMAZON RETAIL | 2025-10-10 | 630.0 | 90.0 | 1/1 |
| Taxi | skew | UBER INDIA | 2025-12-08 | 441.0 | 21.0 | 1/1 |

## Field-Level Accuracy Comparison

| Field | OCR + Rules Only | OCR + Rules + AI |
|---|---:|---:|
| `merchant` | 100.0% | 100.0% |
| `date` | 100.0% | 100.0% |
| `total` | 70.0% | 70.0% |
| `tax` | 100.0% | 100.0% |
| `item_count` | 100.0% | 100.0% |
