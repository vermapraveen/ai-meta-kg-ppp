# expect-focus: ent:distinction/fx-anti--fx-pattern
# expect-path: criterion
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
DELETE { ?d mkg:criterion ?c } INSERT { ?d mkg:criterion "x" } WHERE { ?d a mkg:Distinction ; mkg:criterion ?c }
