# Phase 0 data coverage report

Generated: 2026-12-09T03:01:28+00:00

| Source | Status | Checks passed |
|---|---|---|
| frankfurter | ok | 4/4 |
| currency_api | ok | 5/5 |
| gold | failed | 3/4 |
| world_bank | ok | 18/18 |

## frankfurter

### Checks

- **PASS** range endpoint reachable (27/33 yearly calls succeeded)
- **PASS** EGP history starts by 2000-01-01 (overall first date: 1994-03-24)
- **PASS** data is recent (last date: 2026-12-09, today: 2026-12-09)
- **PASS** all 6 quotes present (all present)

### Summary

```json
{
  "overall_first": "1994-03-24",
  "overall_last": "2026-12-09",
  "yearly_calls": 33,
  "failed_calls": 6,
  "quotes": {
    "USD": {
      "first": "1994-03-24",
      "last": "2026-12-09",
      "count": 9472,
      "gap_count": 2,
      "gaps": [
        {
          "after": "2014-12-31",
          "before": "2020-01-01",
          "days": 1827
        },
        {
          "after": "2012-12-31",
          "before": "2014-01-01",
          "days": 366
        }
      ]
    },
    "EUR": {
      "first": "1999-01-01",
      "last": "2026-12-09",
      "count": 8014,
      "gap_count": 2,
      "gaps": [
        {
          "after": "2014-12-31",
          "before": "2020-01-01",
          "days": 1827
        },
        {
          "after": "2012-12-31",
          "before": "2014-01-01",
          "days": 366
        }
      ]
    },
    "GBP": {
      "first": "1994-03-24",
      "last": "2026-12-09",
      "count": 9758,
      "gap_count": 2,
      "gaps": [
        {
          "after": "2014-12-31",
          "before": "2020-01-01",
          "days": 1827
        },
        {
          "after": "2012-12-31",
          "before": "2014-01-01",
          "days": 366
        }
      ]
    },
    "SAR": {
      "first": "1994-03-24",
      "last": "2026-12-09",
      "count": 9108,
      "gap_count": 2,
      "gaps": [
        {
          "after": "2014-12-31",
          "before": "2020-01-01",
          "days": 1827
        },
        {
          "after": "2012-12-31",
          "before": "2014-01-01",
          "days": 366
        }
      ]
    },
    "AED": {
      "first": "1996-04-11",
      "last": "2026-12-09",
      "count": 8924,
      "gap_count": 2,
      "gaps": [
        {
          "after": "2014-12-31",
          "before": "2020-01-01",
          "days": 1827
        },
        {
          "after": "2012-12-31",
          "before": "2014-01-01",
          "days": 366
        }
      ]
    },
    "CNY": {
      "first": "1994-03-24",
      "last": "2026-12-09",
      "count": 9296,
      "gap_count": 2,
      "gaps": [
        {
          "after": "2014-12-31",
          "before": "2020-01-01",
          "days": 1827
        },
        {
          "after": "2012-12-31",
          "before": "2014-01-01",
          "days": 366
        }
      ]
    }
  },
  "sample_egp_per_usd": {
    "latest": {
      "date": "2026-12-09",
      "usd_per_egp": 0.018517,
      "egp_per_usd": 54.00442836312578
    },
    "2024-03-05": {
      "usd_per_egp": 0.032369,
      "egp_per_usd": 30.89375637183725
    },
    "2024-03-07": {
      "usd_per_egp": 0.020208,
      "egp_per_usd": 49.48535233570863
    }
  },
  "provider_values_in_rows": [],
  "providers_with_egp": [
    "BAM",
    "BDI",
    "BIS",
    "BNA",
    "BNM",
    "BNR",
    "BOI",
    "BOM",
    "CBA",
    "CBAR",
    "CBE",
    "CBG",
    "CBKKW",
    "CBM",
    "CBO",
    "CBR",
    "CBSL",
    "CBU",
    "HMRC",
    "INFOREURO",
    "JPC",
    "LB",
    "NBG",
    "NBK",
    "NBP",
    "NBT",
    "NBU",
    "PMA",
    "SAMA",
    "UST"
  ]
}
```

### Notes

- 2013: HTTP 429
- 2015: HTTP 429
- 2016: HTTP 429
- 2017: HTTP 429
- 2018: HTTP 429
- 2019: HTTP 429
- response shape seen: list

## currency_api

### Checks

- **PASS** latest file reachable (339 codes)
- **PASS** xau present
- **PASS** btc present
- **PASS** first available date found (2024-03-02)
- **PASS** sample coverage >= 95% (100.0% of 66 sampled dates)

### Summary

```json
{
  "latest_date": "2026-12-08",
  "assets_present_latest": [
    "xau",
    "xag",
    "btc",
    "eth"
  ],
  "total_codes_latest": 339,
  "implied_egp_per_unit": {
    "usd": 54.11714001305522,
    "xau": 204766.09885914772,
    "btc": 2574142.4456808968
  },
  "first_available_date": "2024-03-02",
  "sample_size": 66,
  "sample_missing_count": 0,
  "sample_missing_dates": [],
  "asset_first_sampled_date": {
    "xau": "2024-03-15",
    "xag": "2024-03-15",
    "btc": "2024-03-15",
    "eth": "2024-03-15"
  },
  "calls_made": 85,
  "sample_coverage": 1.0
}
```

## gold

### Checks

- **PASS** endpoint reachable (status=200 error=None rows=1769)
- **PASS** covers 1994 onward (has row in <=1994: True; years missing: [])
- **PASS** prices positive (0 non-positive prices)
- **FAIL** data is recent (last date 2026-02-20 is 292 days before 2026-12-09)

### Summary

```json
{
  "total_rows": 1769,
  "first_date": "1258-01-01",
  "last_date": "2026-02-20",
  "rows_by_source": {
    "measuringworth_british (GBP)": {
      "count": 460,
      "first": "1258-01-01",
      "last": "1717-01-01"
    },
    "measuringworth_london": {
      "count": 10,
      "first": "1950-01-01",
      "last": "1959-01-01"
    },
    "measuringworth_london (GBP)": {
      "count": 74,
      "first": "1718-01-01",
      "last": "1791-01-01"
    },
    "measuringworth_london (GBP->USD)": {
      "count": 158,
      "first": "1792-01-01",
      "last": "1949-01-01"
    },
    "worldbank": {
      "count": 781,
      "first": "1960-01-01",
      "last": "2024-12-01"
    },
    "yahoo_finance": {
      "count": 286,
      "first": "2025-01-02",
      "last": "2026-02-20"
    }
  },
  "grain_by_period": [
    {
      "from_year": 1994,
      "to_year": 2024,
      "grain": "monthly"
    },
    {
      "from_year": 2025,
      "to_year": 2025,
      "grain": "daily"
    },
    {
      "from_year": 2026,
      "to_year": 2026,
      "grain": "other"
    }
  ],
  "first_daily_date": null,
  "sample_prices": {
    "2016-11-01": {
      "date": "2016-11-01",
      "price": 1238.35,
      "source": "worldbank"
    },
    "2024-03-01": {
      "date": "2024-03-01",
      "price": 2158.01,
      "source": "worldbank"
    }
  }
}
```

### Notes

- Assumed shape: bare array of {date, price, source}; wrapped objects are also tolerated. Older rows may be priced in other currencies (source names hint at this).
- Backup source: World Bank Pink Sheet (monthly commodity prices xlsx). Not probed here.

## world_bank

### Checks

- **PASS** NY.GDP.MKTP.CD reachable (66 rows)
- **PASS** NY.GDP.MKTP.CD covers 1994 (first non-null year: 1960)
- **PASS** NY.GDP.MKTP.CD recent (last non-null year: 2025, today: 2026)
- **PASS** FP.CPI.TOTL.ZG reachable (66 rows)
- **PASS** FP.CPI.TOTL.ZG covers 1994 (first non-null year: 1960)
- **PASS** FP.CPI.TOTL.ZG recent (last non-null year: 2025, today: 2026)
- **PASS** FP.CPI.TOTL reachable (66 rows)
- **PASS** FP.CPI.TOTL covers 1994 (first non-null year: 1960)
- **PASS** FP.CPI.TOTL recent (last non-null year: 2025, today: 2026)
- **PASS** SL.UEM.TOTL.ZS reachable (66 rows)
- **PASS** SL.UEM.TOTL.ZS covers 1994 (first non-null year: 1991)
- **PASS** SL.UEM.TOTL.ZS recent (last non-null year: 2025, today: 2026)
- **PASS** SP.POP.TOTL reachable (66 rows)
- **PASS** SP.POP.TOTL covers 1994 (first non-null year: 1960)
- **PASS** SP.POP.TOTL recent (last non-null year: 2025, today: 2026)
- **PASS** PA.NUS.FCRF reachable (66 rows)
- **PASS** PA.NUS.FCRF covers 1994 (first non-null year: 1960)
- **PASS** PA.NUS.FCRF recent (last non-null year: 2025, today: 2026)

### Summary

```json
{
  "NY.GDP.MKTP.CD": {
    "name": "GDP (current US$)",
    "first_year": 1960,
    "last_year": 2025,
    "count": 66,
    "null_years": [],
    "lastupdated": "2026-11-11",
    "values": {
      "2016": 332441717791.411,
      "2017": 248362771739.13,
      "2023": 395926071447.591,
      "2024": 389059910593.1
    }
  },
  "FP.CPI.TOTL.ZG": {
    "name": "Inflation, consumer prices (annual %)",
    "first_year": 1960,
    "last_year": 2025,
    "count": 66,
    "null_years": [],
    "lastupdated": "2026-11-11",
    "values": {
      "2016": 13.8136062148289,
      "2017": 29.5066083940038,
      "2023": 33.8847763115546,
      "2024": 28.2705899322082
    }
  },
  "FP.CPI.TOTL": {
    "name": "Consumer price index (2010 = 100)",
    "first_year": 1960,
    "last_year": 2025,
    "count": 66,
    "null_years": [],
    "lastupdated": "2026-11-11",
    "values": {
      "2016": 178.441948479441,
      "2017": 231.0941154279,
      "2023": 486.342894474661,
      "2024": 623.834899836024
    }
  },
  "SL.UEM.TOTL.ZS": {
    "name": "Unemployment, total (% of total labor force) (modeled ILO estimate)",
    "first_year": 1991,
    "last_year": 2025,
    "count": 35,
    "null_years": [],
    "lastupdated": "2026-11-11",
    "values": {
      "2016": 12.45,
      "2017": 11.767,
      "2023": 6.753,
      "2024": 6.817
    }
  },
  "SP.POP.TOTL": {
    "name": "Population, total",
    "first_year": 1960,
    "last_year": 2025,
    "count": 66,
    "null_years": [],
    "lastupdated": "2026-11-11",
    "values": {
      "2016": 101644589,
      "2017": 103696057,
      "2023": 114535772,
      "2024": 116538258
    }
  },
  "PA.NUS.FCRF": {
    "name": "Official exchange rate (LCU per US$, period average)",
    "first_year": 1960,
    "last_year": 2025,
    "count": 66,
    "null_years": [],
    "lastupdated": "2026-11-11",
    "values": {
      "2016": 10.0254007885464,
      "2017": 17.7825335150635,
      "2023": 30.626413698031,
      "2024": 45.29926
    }
  }
}
```

### Notes

- Errors from this API come back as HTTP 200 with a 'message' array; handled.
