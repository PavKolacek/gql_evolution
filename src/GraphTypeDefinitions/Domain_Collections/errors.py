"""Slovník chybových kódů (UUID) resolverů domény Collections.

Kód identifikuje místo (mutaci), kde vznikla neočekávaná chyba; používá se jako výchozí
`code` v CreateErrorCallback. Chyby se svým vlastním kódem ze služeb (viz
src/ServiceDefinitions/Domain_Collections/errors.py) ho při vrácení přebíjejí.
Kódy jsou stabilní: nikdy je nepřepisuj, jen přidávej nové.
"""

GQL_ENTITY_TYPE_INSERT  = "a1c4e7b2-3d58-4f90-8b16-72e5d0a9c341"
GQL_ENTITY_TYPE_UPDATE  = "0e9b52d8-6a1f-47c3-9d84-b3f7a2c60e15"
GQL_ENTITY_TYPE_DELETE  = "d47f1a63-8c20-4e95-a0b7-5c9e3d12f8a6"
GQL_COLLECTION_INSERT   = "3b8d0e57-f2a4-4c61-85d9-e1a6c7b40f92"
GQL_COLLECTION_UPDATE   = "96a2c4f0-1e7d-4b38-a5c1-0d8f3b6e7a24"
GQL_COLLECTION_DELETE   = "5e1f8b3a-c9d2-4076-b4e8-a7036d5c1f90"
GQL_ITEM_INSERT         = "c20d6a95-47e3-4f18-9b0c-8e5a1d7f3b62"
GQL_ITEM_MOVE           = "7f35b1e8-0a9c-4d24-8c76-2b4e9f0a5d13"
GQL_ITEM_DELETE         = "e86c3d02-b5f7-41a9-a238-6d0c9e1b7f45"

GQL_ERROR_CODES: dict[str, str] = {
    GQL_ENTITY_TYPE_INSERT: "Neočekávaná chyba v mutaci entity_type_insert.",
    GQL_ENTITY_TYPE_UPDATE: "Neočekávaná chyba v mutaci entity_type_update.",
    GQL_ENTITY_TYPE_DELETE: "Neočekávaná chyba v mutaci entity_type_delete.",
    GQL_COLLECTION_INSERT: "Neočekávaná chyba v mutaci collection_insert.",
    GQL_COLLECTION_UPDATE: "Neočekávaná chyba v mutaci collection_update.",
    GQL_COLLECTION_DELETE: "Neočekávaná chyba v mutaci collection_delete.",
    GQL_ITEM_INSERT: "Neočekávaná chyba v mutaci collection_item_insert.",
    GQL_ITEM_MOVE: "Neočekávaná chyba v mutaci collection_item_update (přesun).",
    GQL_ITEM_DELETE: "Neočekávaná chyba v mutaci collection_item_delete.",
}