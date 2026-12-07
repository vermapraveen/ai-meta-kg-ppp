# expect-focus: ent:assertion/fx-assertion
# expect-message: must target a QualityAttribute
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
DELETE { ?a mkg:assertionObject ?o } INSERT { ?a mkg:assertionObject ent:fx-problem } WHERE { ?a mkg:id "fx-assertion" ; mkg:assertionObject ?o }
