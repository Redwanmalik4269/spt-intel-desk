"""One module per source. Each module exposes run(ctx) -> ParseResult.

A layout change at one publisher breaks only that module; the runner catches the error,
marks the source FAILED, keeps the last values and carries on with the others.
"""
