# expect-focus: ent:assertion/fx-assertion
# expect-message: verified source
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
DELETE { ?s mkg:sourceStatus ?st } INSERT { ?s mkg:sourceStatus "lead" } WHERE { ?s mkg:id "src-verified" ; mkg:sourceStatus ?st }
