"""Visual debugger for the MicroWorld simulator (pygame).

Read-only with respect to world logic: every transition goes through
MicroWorldEnv.step(), every observation through observe(), every string
through serialize_observation(), and the witness comes from
verify_solvability(). The `microworld` package never imports this package.
"""
