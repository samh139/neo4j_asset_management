// 1. Uniqueness Constraints for Fast Indexing & Data Integrity
CREATE CONSTRAINT asset_id_unique IF NOT EXISTS FOR (a:Asset) REQUIRE a.id IS UNIQUE;
CREATE CONSTRAINT location_id_unique IF NOT EXISTS FOR (l:Location) REQUIRE l.id IS UNIQUE;
CREATE CONSTRAINT component_id_unique IF NOT EXISTS FOR (c:Component) REQUIRE c.id IS UNIQUE;

// 2. Create Plant Locations
MERGE (l1:Location {id: "LOC-01", name: "Pump House North", zone: "Zone-A", floor: "Ground"})
MERGE (l2:Location {id: "LOC-02", name: "Process Bay 4", zone: "Zone-B", floor: "Level-2"})

// 3. Create Industrial Assets
MERGE (a1:Asset {
    id: "P-101",
    name: "Primary Cooling Water Pump",
    type: "Centrifugal Pump",
    status: "RUNNING",
    criticality: "HIGH",
    manufacturer: "Flowserve"
})
MERGE (a2:Asset {
    id: "M-202",
    name: "P-101 Main Drive Motor",
    type: "Induction Motor",
    status: "RUNNING",
    criticality: "HIGH",
    manufacturer: "Siemens"
})
MERGE (a3:Asset {
    id: "V-305",
    name: "Discharge Isolation Valve",
    type: "Motorized Gate Valve",
    status: "OPEN",
    criticality: "MEDIUM",
    manufacturer: "Emerson"
})
MERGE (a4:Asset {
    id: "HX-401",
    name: "Main Reactor Heat Exchanger",
    type: "Shell and Tube Heat Exchanger",
    status: "RUNNING",
    criticality: "CRITICAL",
    manufacturer: "Alfa Laval"
})
MERGE (a5:Asset {
    id: "P-102",
    name: "Standby Cooling Water Pump",
    type: "Centrifugal Pump",
    status: "STANDBY",
    criticality: "HIGH",
    manufacturer: "Flowserve"
})

// 4. Create Sub-Components
MERGE (c1:Component {id: "CMP-01", name: "Mechanical Seal Assembly", criticality: "HIGH", part_number: "FS-9921"})
MERGE (c2:Component {id: "CMP-02", name: "Drive-End Ball Bearing", criticality: "MEDIUM", part_number: "SKF-6312"})
MERGE (c3:Component {id: "CMP-03", name: "Stator Winding", criticality: "HIGH", part_number: "SIE-8840"})
MERGE (c4:Component {id: "CMP-04", name: "Electric Actuator", criticality: "MEDIUM", part_number: "EMR-410"})
MERGE (c5:Component {id: "CMP-05", name: "Titanium Tube Bundle", criticality: "CRITICAL", part_number: "AL-7720"})

// 5. Wire Location Relationships
MERGE (a1)-[:LOCATED_IN]->(l1)
MERGE (a2)-[:LOCATED_IN]->(l1)
MERGE (a5)-[:LOCATED_IN]->(l1)
MERGE (a3)-[:LOCATED_IN]->(l2)
MERGE (a4)-[:LOCATED_IN]->(l2)

// 6. Wire Component Relationships
MERGE (a1)-[:HAS_COMPONENT]->(c1)
MERGE (a1)-[:HAS_COMPONENT]->(c2)
MERGE (a2)-[:HAS_COMPONENT]->(c3)
MERGE (a3)-[:HAS_COMPONENT]->(c4)
MERGE (a4)-[:HAS_COMPONENT]->(c5)

// 7. Wire Process Flow & Dependency Topology
// Motor M-202 drives Pump P-101 -> flows through Valve V-305 -> cools Heat Exchanger HX-401
MERGE (a2)-[:DRIVES]->(a1)
MERGE (a1)-[:CONNECTED_TO {flow_medium: "Chilled Water", pipe_id: "PIPE-101A"}]->(a3)
MERGE (a3)-[:CONNECTED_TO {flow_medium: "Chilled Water", pipe_id: "PIPE-101B"}]->(a4)
MERGE (a5)-[:BACKUP_FOR]->(a1)
