# Newelle-Coding
Advanced coding capabilities for Newelle

Based on the `newelle_code.py` file, here are the available tools:

- read
Read a file from the local filesystem, optionally limited to a specific line range (via line_offset and line_limit).

- write
Create or completely overwrite a file with new content. Intended for new files or full rewrites.

- edit
Perform an exact string replacement in an existing file. Fails if the target string is missing or ambiguous unless replace_all is enabled.

- grep
Search for a regular expression across files matching a glob pattern, returning matching lines with file names and line numbers.

- glob
Find file paths that match a glob pattern, with safeguards against overly broad or excessively large matches.

- todo
Manage and display a session-wide todo list, tracking task titles and statuses (not-started, in-progress, completed) and rendering them as an interactive widget.
