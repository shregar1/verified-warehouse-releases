# Alpha canvases

[Back to Alpha](../README.md) · [Database views](#database-views) · [API views](#api-views)

These screenshots show the saved Alpha project in Rela. Use **Light** or **Dark** below each view to inspect it at full resolution.

## Database views

The combined canvas includes each feature once. The individual views show the tables and connections owned by that feature.

### Combined database

The five linked feature canvases resolve to 24 logical tables, 243 columns and 26 links. Four links cross from the TPC-H snapshot into the product definitions. The remaining 22 belong to individual features.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-db-combined-dark.jpg">
  <img src="alpha-db-combined-light.jpg" alt="All 24 Alpha tables and their 26 relationships across the five database features in Rela" width="100%">
</picture>

Full size · [Light](alpha-db-combined-light.jpg) · [Dark](alpha-db-combined-dark.jpg)

### TPC-H sources

Start at lineitem. Follow the order to its customer, nation and region for Sales, or follow the part and supplier keys for supply data. These nine joins describe how the source records relate.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-db-sources-dark.jpg">
  <img src="alpha-db-sources-light.jpg" alt="The eight TPC-H tables with joins from line items to orders, customers, suppliers and parts" width="100%">
</picture>

Full size · [Light](alpha-db-sources-light.jpg) · [Dark](alpha-db-sources-dark.jpg)

### Data products

The shared order line feeds two independent daily aggregates. Reporting joins them by month. The DSML editor shows the grain and the calculation that each version must satisfy.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-db-products-dark.jpg">
  <img src="alpha-db-products-light.jpg" alt="The shared line model feeding Sales and Fulfillment, with both daily products feeding the monthly summary" width="100%">
</picture>

Full size · [Light](alpha-db-products-light.jpg) · [Dark](alpha-db-products-dark.jpg)

### Publication and replay

Slot 1 points to the active release. The release manifest maps products to verified artifacts. A keyed retry can return the recorded manifest even after another release becomes active.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-db-publication-dark.jpg">
  <img src="alpha-db-publication-light.jpg" alt="The active release pointer, release manifest, verified artifacts, source snapshot and replay records" width="100%">
</picture>

Full size · [Light](alpha-db-publication-light.jpg) · [Dark](alpha-db-publication-dark.jpg)

### Accounts and sessions

The two SQLite foreign keys connect a user to a role and a session to a user. Removing an account deletes its sessions. External revocations have a separate expiry.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-db-accounts-dark.jpg">
  <img src="alpha-db-accounts-light.jpg" alt="SQLite users linked to roles and sessions, with a separate table for revoked tokens" width="100%">
</picture>

Full size · [Light](alpha-db-accounts-light.jpg) · [Dark](alpha-db-accounts-dark.jpg)

### Optional controls

The PostgreSQL audit record, MongoDB blocklist and Redis quota counter live in separate stores. The diagram shows them independently because they have no database joins.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-db-controls-dark.jpg">
  <img src="alpha-db-controls-light.jpg" alt="PostgreSQL audit records, MongoDB blocklist entries and Redis rate limits" width="100%">
</picture>

Full size · [Light](alpha-db-controls-light.jpg) · [Dark](alpha-db-controls-dark.jpg)

## API views

The first two screenshots cover the entire Alpha API collection. The feature maps put all five operations for each folder on one page.

### Combined API · requests 1–8

The collection lists all ten requests in two folders. The first page maps the five account operations plus the health check, product catalog and product sample.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-api-map-dark.jpg">
  <img src="alpha-api-map-light.jpg" alt="Requests 1–8 in Rela, covering the five account operations, health, product catalog and product sample" width="100%">
</picture>

Full size · [Light](alpha-api-map-light.jpg) · [Dark](alpha-api-map-dark.jpg)

### Combined API · requests 9–10

The second page shows the two release operations. Readers can inspect the active manifest. Operators can request a refresh and wait for publication.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-api-releases-dark.jpg">
  <img src="alpha-api-releases-light.jpg" alt="Requests 9–10 in Rela, showing GET /release and POST /refresh" width="100%">
</picture>

Full size · [Light](alpha-api-releases-light.jpg) · [Dark](alpha-api-releases-dark.jpg)

### Accounts API

The five account requests cover user creation, sign-in, current identity, sign-out and removal. Only an operator can create or remove an account.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-api-accounts-dark.jpg">
  <img src="alpha-api-accounts-light.jpg" alt="The five account requests for creating and removing users, signing in, checking identity and signing out" width="100%">
</picture>

Full size · [Light](alpha-api-accounts-light.jpg) · [Dark](alpha-api-accounts-dark.jpg)

### Warehouse API

All five warehouse operations appear together here. Health is public, the three reads require a reader, and refresh requires an operator.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-api-warehouse-dark.jpg">
  <img src="alpha-api-warehouse-light.jpg" alt="The five warehouse requests for health, product definitions, samples, the active release and refreshes" width="100%">
</picture>

Full size · [Light](alpha-api-warehouse-light.jpg) · [Dark](alpha-api-warehouse-dark.jpg)

### Refresh request and response

The request editor shows the JSON body for POST /refresh and a saved HTTP 200 example. Compare the release ID and its four artifact IDs when investigating a retry. This example does not issue a live refresh.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="alpha-api-request-dark.jpg">
  <img src="alpha-api-request-light.jpg" alt="The POST /refresh JSON request and a saved HTTP 200 response with the release and artifact IDs" width="100%">
</picture>

Full size · [Light](alpha-api-request-light.jpg) · [Dark](alpha-api-request-dark.jpg)
