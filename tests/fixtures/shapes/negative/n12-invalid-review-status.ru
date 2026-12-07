# expect-focus: ent:fx-quality
# expect-path: reviewStatus
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
DELETE { ent:fx-quality mkg:reviewStatus ?s } INSERT { ent:fx-quality mkg:reviewStatus "done" } WHERE { ent:fx-quality mkg:reviewStatus ?s }
