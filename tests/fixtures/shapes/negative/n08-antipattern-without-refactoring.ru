# expect-focus: ent:fx-anti
# expect-path: refactoredSolution
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
DELETE WHERE { ent:fx-anti mkg:refactoredSolution ?r }
