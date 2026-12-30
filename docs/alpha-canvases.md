# Alpha canvases

[Back to Alpha](../README.md) · [Database views](#database-views) · [API views](#api-views)

Open any screenshot at full size to read the fields or request details. These dark-mode captures show the saved Alpha project in Rela.

## Database views

The combined canvas includes each feature once. The individual views show the tables and connections owned by that feature.

### Combined database

The five linked feature canvases resolve to 24 logical tables, 243 columns and 26 links. Four links cross from the TPC-H snapshot into the product definitions. The remaining 22 belong to individual features.

[![Combined database in Rela](alpha-db-combined-dark.jpg)](alpha-db-combined-dark.jpg)

### TPC-H sources

Start at lineitem. Follow the order to its customer, nation and region for Sales, or follow the part and supplier keys for supply data. These nine joins describe how the source records relate.

[![TPC-H sources in Rela](alpha-db-sources-dark.jpg)](alpha-db-sources-dark.jpg)

### Data products

The shared order line feeds two independent daily aggregates. Reporting joins them by month. The DSML editor shows the grain and the calculation that each version must satisfy.

[![Data products in Rela](alpha-db-products-dark.jpg)](alpha-db-products-dark.jpg)

### Publication and replay

Slot 1 points to the active release. The release manifest maps products to verified artifacts. A keyed retry can return the recorded manifest even after another release becomes active.

[![Publication and replay in Rela](alpha-db-publication-dark.jpg)](alpha-db-publication-dark.jpg)

### Accounts and sessions

The two SQLite foreign keys connect a user to a role and a session to a user. Removing an account deletes its sessions. External revocations have a separate expiry.

[![Accounts and sessions in Rela](alpha-db-accounts-dark.jpg)](alpha-db-accounts-dark.jpg)

### Optional controls

The PostgreSQL audit record, MongoDB blocklist and Redis quota counter live in separate stores. The diagram shows them independently because they have no database joins.

[![Optional controls in Rela](alpha-db-controls-dark.jpg)](alpha-db-controls-dark.jpg)

## API views

The first two screenshots cover the entire Alpha API collection. The feature maps put all five operations for each folder on one page.

### Combined API · requests 1–8

The collection lists all ten requests in two folders. The first page maps the five account operations plus the health check, product catalog and product sample.

[![Combined API · requests 1–8 in Rela](alpha-api-map-dark.jpg)](alpha-api-map-dark.jpg)

### Combined API · requests 9–10

The second page shows the two release operations. Readers can inspect the active manifest. Operators can request a refresh and wait for publication.

[![Combined API · requests 9–10 in Rela](alpha-api-releases-dark.jpg)](alpha-api-releases-dark.jpg)

### Accounts API

The five account requests cover user creation, sign-in, current identity, sign-out and removal. Only an operator can create or remove an account.

[![Accounts API in Rela](alpha-api-accounts-dark.jpg)](alpha-api-accounts-dark.jpg)

### Warehouse API

All five warehouse operations appear together here. Health is public, the three reads require a reader, and refresh requires an operator.

[![Warehouse API in Rela](alpha-api-warehouse-dark.jpg)](alpha-api-warehouse-dark.jpg)

### Refresh request and response

The request editor shows the JSON body for POST /refresh and a saved HTTP 200 example. Compare the release ID and its four artifact IDs when investigating a retry. This example does not issue a live refresh.

[![Refresh request and response in Rela](alpha-api-request-dark.jpg)](alpha-api-request-dark.jpg)
