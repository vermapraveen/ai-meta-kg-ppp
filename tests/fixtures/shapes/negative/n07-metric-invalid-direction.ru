# expect-focus: ent:fx-metric
# expect-path: direction
PREFIX mkg: <https://ai-mkg.example.org/ontology#>
PREFIX ent: <https://ai-mkg.example.org/id/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
DELETE { ent:fx-metric mkg:direction ?d } INSERT { ent:fx-metric mkg:direction "up" } WHERE { ent:fx-metric mkg:direction ?d }
