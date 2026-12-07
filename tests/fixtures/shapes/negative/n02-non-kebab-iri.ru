# expect-focus: ent:Bad_Entity
# expect-message: Knowledge entity IRIs
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
INSERT DATA { ent:Bad_Entity a mkg:Concept }
