# Legal Disclaimers & Product Boundaries

All UI surfaces, API responses, and generated reports must adhere to the following boundaries (enforced by `backend/app/core/disclaimers.py`):

1. **Decision-Support Only:** PropAgent AI is not a property dealer, lawyer, surveyor, or government verification service.
2. **Valuations:** Always presented as estimates with a range and confidence level, never as confirmed transaction prices.
3. **Asking vs Transaction Prices:** Listing prices are seller asking prices and must be labelled "Asking price".
4. **Document Processing:** Named **"Document Completeness & Red-Flag Extraction"**. OCR extracts text and cannot prove legal authenticity, ownership, or encumbrance. Forbidden phrases include *"Legal Verification Complete"*, *"Legally Verified"*, and *"100% Safe"*.
5. **Investment Metrics:** Yield, ROI, and cash-flow projections are assumption-based estimates, never guaranteed returns.
6. **Risk & Anomalies:** Anomaly scores are investigation signals (*"potential issue — needs review"*), never claims of fraud.
7. **Illustrative Data:** Synthetic or example data must be labelled **"Illustrative — not real market data"**.
