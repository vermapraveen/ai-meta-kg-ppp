# expect-focus: ent:fx-pattern
# expect-message: must not relate to itself
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
INSERT DATA { ent:fx-pattern mkg:complements ent:fx-pattern }
