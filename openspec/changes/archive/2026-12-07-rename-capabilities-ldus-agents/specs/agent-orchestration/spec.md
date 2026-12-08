## MODIFIED Requirements

### Requirement: Parallel writes are not lost
Agents that run at the same time SHALL write shared list and dict keys to their own partition. A merge step after each join SHALL fold the partitions back into the shared key and clear them. Readers and the gate SHALL see any unmerged partitions as already merged. This SHALL hold whether the parallel agents run in one process or in separate LDU replicas. Which agents write to partitions SHALL be fixed by configuration, not by which agents a process happens to build.

#### Scenario: Two screening agents append checks
- **WHEN** the sanctions and adverse media agents each record a check in parallel
- **THEN** after the merge, the shared checks list contains both records

#### Scenario: Parallel agents in separate processes
- **WHEN** the four narrative drafters run at the same time on different `narrative` replicas, each saving its section
- **THEN** after the merge, all four sections are present, and no replica's session write overwrites another's
