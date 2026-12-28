# Policy documents

Add approved PDF policy sources here, using `<AIRLINE_CODE>__<topic>.pdf`
filenames. For example, `QP__baggage.pdf`. Use `ALL__<topic>.pdf` only for
regulator or generally applicable material.

Add matching source metadata to `ingest/sources.csv`: title, source URL,
airline code, topic, region, trip type, last-checked date, section, and
source type. Confirm the publisher's terms permit indexing; do not commit
restricted or customer-provided documents.

Build the searchable library with `python -m ingest.build_library`. Stop the
API first when using local Qdrant because its folder cannot be opened by two
processes at once.
