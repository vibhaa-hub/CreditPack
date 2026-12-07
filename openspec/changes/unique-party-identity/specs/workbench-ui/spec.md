# Spec Delta

## ADDED Requirements

### Requirement: Parties shown with their IDs
Wherever the workbench shows a party (the parties table, check register, open hits, dispositions, discrepancies and exceptions), it SHALL show the party ID next to the name. The parties table SHALL also show each party's roles and identifiers (date of birth, nationality, officer ID, company number).

#### Scenario: Namesakes distinguishable
- **WHEN** a case has `P-1` and `P-2`, both named "John Smith"
- **THEN** the Checks tab shows "John Smith (P-1)" and "John Smith (P-2)" on separate register lines

### Requirement: Manual checks pick a party
The manual-check dialog SHALL let the analyst choose the party from the case's parties (shown by name and party ID) rather than type a name.

#### Scenario: Party picker
- **WHEN** an analyst opens the manual-check dialog
- **THEN** the party field lists each party as "<name> (<party ID>)", and free text is not accepted

### Requirement: Possible duplicates can be resolved in the workbench
The Evidence tab SHALL list unresolved possible duplicates, showing both parties with their identifiers and recorded checks. The case owner SHALL be able to open a dialog to confirm the parties are distinct or merge them, with a required reason.

#### Scenario: Owner resolves a duplicate
- **WHEN** the case owner opens the duplicate dialog for `P-1` and `P-2` and chooses "distinct" with a reason
- **THEN** the possible duplicate is shown as resolved, and the R1 gap disappears from the Gate tab
