"""Use cases: one module per command, orchestrating domain rules and ports (spec 5.1).

Use cases may read and write files inside the scratch directories they are given (exported
trees, evaluation trees). Every other interaction with the outside world goes through a port.
"""
