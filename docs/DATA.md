# Data and reuse

The input is the [Tardis.dev first-of-month sample](https://docs.tardis.dev/downloadable-csv-files/api) of [Deribit](https://docs.tardis.dev/historical-data-details/deribit) BTC-PERPETUAL and ETH-PERPETUAL quotes. Each CSV row contains an exchange timestamp, collector receipt time, best bid, ask and sizes. The quotes are a normalized view of order-book updates. Receipt gaps can reflect inactivity, collection problems or exchange conditions. The files cannot tell us which.

- [BTC manifest](manifest.csv) and [ETH manifest](eth.csv) give every first-of-month source URL, compressed size and SHA-256 of the **decompressed CSV bytes**. This tolerates recompression but stops on an upstream data change. Each instrument has its own cache.
- [BTC quality](../results/quality.csv) and [ETH quality](../results/eth/quality.csv) include tie counts, reversed exchange clocks, gaps, valid anchors, directional counts and rows checked against the reference. A single instrument's collector clock defines causality. There is no cross-venue clock merge.
- Downloading the samples is subject to [Tardis.dev's licence](https://docs.tardis.dev/legal/terms-of-service), particularly clauses 9.1–9.5. Use these for your own research under the applicable terms. The project includes code and non-reconstructive statistics and figures. Keep raw/normalized records, per-update features, fitted weights, score bundles and exact placement paths private. Running the full study retrieves samples from Tardis.dev directly. No API key or order connection is used.

The internal checksums identify inputs. They cannot prove exchange completeness, and a matching rerun cannot rule out errors in the design. The demonstration uses invented integer costs and measured daily summaries only.
