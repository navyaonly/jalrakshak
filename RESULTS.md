# Reading the results

The target is a station reading six hours after the last input. Persistence uses the last measurement unchanged. MAE is mean absolute error in centimetres. Smaller errors are better.

| Evaluation | Cases | Selected method MAE | Persistence MAE |
|---|---:|---:|---:|
| Screened 2026 station-hours | 2,141,783 | 4.63 | 6.15 |
| Observed increase of 10 cm or more | 132,928 | 31.77 | 43.01 |
| June to September | 1,365,174 | 5.40 | 7.43 |
| First run before range checks | 2,163,770 | 10.26 | 12.98 |

Each comparison uses the same hours within its row. Results across the screened and earlier runs are not directly comparable. The screened method beats persistence at 415 of 571 stations, ties at 72 and loses at 84 using rounded MAE. The other 200 records are observations only. A season with little variation can make error small even when sudden rises are difficult to predict.

## Baitarani pilots

The estimated level at Akhuapada has 7.21 cm MAE over 4,057 cases. An alternative retrained using readings delayed by 14 hours has 22.26 cm MAE over 4,035 cases. Different hours qualify in each test.

A separate classifier predicts whether the reading will reach the reference exactly six hours later when starting below it. Each row counts forecast hours. Overlapping hours may reflect the same rise.

| Station | Reference in metres | Detected | Missed | False alarms |
|---|---:|---:|---:|---:|
| Akhuapada | 17.83 | 53 | 11 | 16 |
| Akhuapada | 18.33 | 38 | 7 | 109 |
| Anandpur | 37.44 | 7 | 29 | 20 |
| Anandpur | 38.36 | 11 | 13 | 127 |

These failures are why the product issues no flood alerts. The flood research classifier was explored after examining the 2026 level tests. An independent real-time evaluation remains outstanding.
