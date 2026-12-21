# Data and reuse

## Binance and Bybit

The [archive reader](../src/archives.py) retrieves BTCUSDT book tickers from [Binance](https://github.com/binance/binance-public-data) and BTCUSDT and ETHUSDT order books from [Bybit](https://www.bybit.com/en/derivative-activity/developer/). These studies use the exchanges’ public archives directly. The [original venue protocol](VENUES.md) describes the first comparison. Its closing sentence about summaries applies to that stage. Later experiments include more detailed evidence.

| Evidence | What a reader can recover |
|---|---|
| [Ticket](../results/ticket/) and [paired clocks](../results/lead/) | For 76 dates per instrument on Bybit, the Ticket files give 3,600 half-second direction labels per session. They show when the sampled midpoint rose, fell or stayed flat. They omit move sizes and book depth. Both experiments retain numerical forecasts or loss differences along with the blend decisions. |
| [Reserve](../results/reserve/certificates/) and [Tilt](../results/tilt/certificates/) | Selected sessions include forecast probabilities and labels for independently checking the loss constraints. Other records include blend coefficients, daily scores, timings and simulated outage schedules. |
| [Six ties](../results/midpoint/events.csv) and [one feature change](../results/midpoint/roundoff.json.gz) | Three Binance and three Bybit examples give two bid–ask pairs each, in cents. Two more Bybit pairs show why binary rounding changed a tree decision. The [walkthrough](MIDPOINT-RESULTS.md) connects the arithmetic to the forecast. |

The offline checks start from these research records. To investigate an exchange message, a missing date or a book reconstruction, follow the [source replay](CHECKS.md). The full exchange archives and reconstructed books are excluded. The providers’ terms apply to their data. This inventory grants no separate right to redistribute their feeds.

## Deribit samples from Tardis.dev

The input is the [Tardis.dev first-of-month sample](https://docs.tardis.dev/downloadable-csv-files/api) of [Deribit](https://docs.tardis.dev/historical-data-details/deribit) BTC-PERPETUAL and ETH-PERPETUAL quotes. Each CSV row contains an exchange timestamp, collector receipt time, best bid, ask and sizes. The quotes are a normalized view of order-book updates. Receipt gaps can reflect inactivity, collection problems or exchange conditions. The files cannot tell us which.

- [BTC manifest](manifest.csv) and [ETH manifest](eth.csv) give every first-of-month source URL, compressed size and SHA-256 of the **decompressed CSV bytes**. This tolerates recompression but stops on an upstream data change. Each instrument has its own cache.
- [BTC quality](../results/quality.csv) and [ETH quality](../results/eth/quality.csv) include tie counts, reversed exchange clocks, gaps, valid anchors, directional counts and rows checked against the reference. A single instrument's collector clock defines causality. There is no cross-venue clock merge.
- Downloading the samples is subject to [Tardis.dev's licence](https://docs.tardis.dev/legal/terms-of-service), particularly clauses 9.1–9.5. Use these for your own research under the applicable terms. The Deribit study includes code and non-reconstructive statistics and figures. Keep raw/normalized records, per-update features, fitted weights, score bundles and exact placement paths private. Running the full study retrieves samples from Tardis.dev directly. No API key or order connection is used.

The internal checksums identify inputs. They cannot prove exchange completeness, and a matching rerun cannot rule out errors in the design. The demonstration uses invented integer costs and measured daily summaries only.
