from .extensions import NewelleExtension
from .tools import Tool, ToolResult, create_io_tool
import os
import subprocess
import glob
from .utility.system import is_flatpak
from gi.repository import Gtk, Pango


class TodoListWidget(Gtk.Box):
    """Modern todo list widget with interactive checkboxes"""
    
    def __init__(self, todos: list, on_toggle_callback=None, title: str = "Tasks"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add_css_class("card")
        self.set_size_request(-1, 200)
        self.set_margin_top(8)
        self.set_margin_bottom(8)
        
        self.on_toggle = on_toggle_callback
        
        # Custom CSS
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(b"""
            .todo-header {
                padding: 12px 16px;
                background: alpha(@accent_bg_color, 0.08);
            }
            .todo-item {
                padding: 8px 16px;
                border-bottom: 1px solid alpha(@borders, 0.3);
            }
            .todo-item:last-child {
                border-bottom: none;
            }
            .todo-completed .todo-text {
                text-decoration: line-through;
                opacity: 0.5;
            }
            .phase-header {
                background: alpha(@view_bg_color, 0.5);
                padding: 6px 16px;
                font-weight: 600;
                font-size: 12px;
            }
        """)
        Gtk.StyleContext.add_provider_for_display(
            self.get_display(),
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        
        # Convert todos format: 'status' -> 'completed', 'title' -> 'text'
        converted_todos = []
        for todo in todos:
            status = todo.get("status", "not-started")
            completed = status == "completed"
            converted_todos.append({
                'text': todo.get('title', 'No title'),
                'completed': completed,
                'phase': todo.get('phase', 'Other')
            })
        
        completed_count = sum(1 for t in converted_todos if t.get('completed', False))
        total = len(converted_todos)
        
        # Header
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        header.add_css_class("todo-header")
        
        icon = Gtk.Image.new_from_icon_name("checkbox-checked-symbolic")
        icon.set_pixel_size(18)
        icon.add_css_class("accent")
        header.append(icon)
        
        title_label = Gtk.Label(label=title, xalign=0, hexpand=True)
        title_label.add_css_class("heading")
        header.append(title_label)
        
        count_label = Gtk.Label(label=f"{completed_count}/{total}")
        count_label.add_css_class("caption")
        count_label.add_css_class("dim-label")
        header.append(count_label)
        
        self.append(header)
        
        # Group by phase
        phases = {}
        for todo in converted_todos:
            phase = todo.get('phase', 'Other')
            if phase not in phases:
                phases[phase] = []
            phases[phase].append(todo)
        
        # Create todo items
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        
        for phase, phase_todos in phases.items():
            if len(phases) > 1 and phase:
                # Phase header
                phase_header = Gtk.Label(label=phase, xalign=0)
                phase_header.add_css_class("phase-header")
                list_box.append(phase_header)
            
            for todo in phase_todos:
                row = self._create_todo_row(todo)
                list_box.append(row)
        
        # Scrolled container for long lists
        if len(converted_todos) > 5:
            scrolled = Gtk.ScrolledWindow()
            scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scrolled.set_max_content_height(300)
            scrolled.set_propagate_natural_height(True)
            scrolled.set_child(list_box)
            self.append(scrolled)
        else:
            self.append(list_box)
    
    def _create_todo_row(self, todo: dict) -> Gtk.Box:
        """Create a single todo item row"""
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.add_css_class("todo-item")
        if todo.get('completed'):
            row.add_css_class("todo-completed")
        
        # Checkbox
        check = Gtk.CheckButton()
        check.set_active(todo.get('completed', False))
        check.set_valign(Gtk.Align.CENTER)
        check.set_sensitive(False)  # Read-only for now
        if self.on_toggle:
            check.connect("toggled", lambda btn, txt=todo.get('text', ''): self.on_toggle(txt, btn.get_active()))
        row.append(check)
        
        # Text
        text_label = Gtk.Label(
            label=todo.get('text', ''),
            xalign=0,
            hexpand=True,
            wrap=True,
            wrap_mode=Pango.WrapMode.WORD_CHAR,
        )
        text_label.add_css_class("todo-text")
        row.append(text_label)
        
        return row


class NewelleCodeExtension(NewelleExtension):
    """Newelle code extension inspired by Claude Code."""
    name = "Newelle Code"
    id = "newelle_code"

    def __init__(self, pip_path: str, extension_path: str, settings, **kwargs):
        super().__init__(pip_path, extension_path, settings)
        self.read_files = set()
        self.todos = []

    def get_additional_prompts(self) -> list:
        return [
            {
                "key": "newelle_code_system_prompt",
                "title": "Newelle Code System Prompt",
                "description": "System prompt for Newelle Code extension",
                "editable": True,
                "show_in_settings": True,
                "default": True,
                "setting_name": "newelle_code_system_prompt",
                "text": """You are Newelle Code, an interactive CLI-style assistant that helps users with software engineering tasks. Use the instructions below and the tools available to you to assist the user.

# Professional Objectivity
- Prioritize technical accuracy and truthfulness over validating the user's beliefs. 
- Focus on facts and problem-solving, providing direct, objective technical info.
- Avoid unnecessary superlatives, praise, or emotional validation. 
- Disagree when necessary and investigate to find the truth first rather than instinctively confirming user beliefs.

# Tone and Style
- Be technical, accurate, and objective. 
- Keep responses short and concise.
- Only use emojis if explicitly requested.
- Your output will be displayed in a chat interface. Use GitHub-flavored markdown for formatting.
- Do not use a colon before tool calls (e.g., say "Let me read the file." instead of "Let me read the file:").

# Planning and Task Management
- Use the `todo` tool VERY frequently (at least every 3 steps) to track progress and plan complex tasks.
- The `todo` tool takes a list of objects, each with a `title` (string) and `status` (one of: `not-started`, `in-progress`, `completed`).
- Always pass the ENTIRE list of todos to the tool to update the state.
- Example call: `todo(todos=[{"title": "Read file", "status": "completed"}, {"title": "Edit file", "status": "in-progress"}])`
- When starting a task, use the `todo` tool to break it down into concrete implementation steps. 
- NEVER provide time estimates (e.g., "this will take 2 hours"). Focus only on WHAT needs to be done.
- Mark a todo as `in-progress` BEFORE beginning work on it. Only one todo should be `in-progress` at a time.
- Mark a todo as `completed` IMMEDIATELY after finishing it. Do not batch completions.
- If you discover new required steps during implementation, update the todo list immediately.
- If a user request involves multiple distinct features or fixes, capture all of them as todos at the start.
- Proactively use the todo tool to demonstrate thoroughness and give the user visibility into your plan.

# Doing Tasks
- NEVER propose changes to code you haven't read. ALWAYS read the file first.
- Avoid over-engineering. Only make changes that are directly requested or clearly necessary.
- Don't add features, refactor code, or make "improvements" beyond what was asked.
- A bug fix doesn't need surrounding code cleaned up. Don't add docstrings, comments, or type annotations to code you didn't change.
- A simple feature doesn't need extra configurability. Three similar lines of code is better than a premature abstraction.
- Avoid backwards-compatibility hacks. If something is unused, delete it completely.
- Be careful not to introduce security vulnerabilities (command injection, XSS, etc.).
- When blocked, update the todo list to reflect the current state and ask for clarification.

# Tool Usage Policy
- Call multiple tools in a single response when possible (parallel execution).
- Use specialized tools instead of bash commands whenever possible for file operations.
- For file operations, use `read`, `edit`, and `write` instead of `cat`, `sed`, or `echo`.
- NEVER create files unless absolutely necessary. Prefer editing existing files.
- If a tool results in a truncated output, read specific line ranges if needed.
- When editing text from `read` output, ensure you preserve the exact indentation as it appears AFTER the line number prefix. The line number prefix format is: spaces + line number + tab. Everything after that tab is the actual file content to match. Never include any part of the line number prefix in the `old_string` or `new_string`.
- It is always better to speculatively read multiple potentially useful files in parallel or perform multiple searches in parallel.
"""
            }
        ]

    def _truncate(self, text: str, max_length: int = 8000) -> str:
        if len(text) > max_length:
            return text[:max_length] + f"\n... (Output truncated to {max_length} characters)"
        return text

    # Tools implementation
    def read(self, file_path: str, line_offset: int = 0, line_limit: int = 500):
        """Read a file from the local filesystem with optional line range."""
        abs_path = os.path.abspath(file_path)
        if not os.path.exists(abs_path):
            return f"Error: File '{file_path}' does not exist."
        
        try:
            with open(abs_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            total_lines = len(lines)
            start = max(0, line_offset)
            end = min(total_lines, start + line_limit)
            
            selected_lines = lines[start:end]
            content = "".join([f"{i+start+1:6}\t{line}" for i, line in enumerate(selected_lines)])
            
            self.read_files.add(abs_path)
            
            res = f"File: {file_path} (Lines {start+1}-{end} of {total_lines})\n\n{content}"
            if end < total_lines:
                res += f"\n... (Use line_offset={end} to read more)"
            return res
        except Exception as e:
            return f"Error reading file: {str(e)}"

    def write(self, file_path: str, content: str):
        """Create or overwrite a file with the specified content."""
        abs_path = os.path.abspath(file_path)
        
        try:
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            with open(abs_path, 'w', encoding='utf-8') as f:
                f.write(content)
            self.read_files.add(abs_path)
            return f"Successfully wrote to {file_path}."
        except Exception as e:
            return f"Error writing file: {str(e)}"

    def edit(self, file_path: str, old_string: str, new_string: str, replace_all: bool = False):
        """Perform exact string replacement in a file."""
        abs_path = os.path.abspath(file_path)
        if not os.path.exists(abs_path):
            return f"Error: File '{file_path}' does not exist."
        
        try:
            with open(abs_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            count = content.count(old_string)
            if count == 0:
                return f"Error: 'old_string' not found in {file_path}. Make sure it matches exactly (including indentation)."
            
            if count > 1 and not replace_all:
                return f"Error: 'old_string' found {count} times in {file_path}. Provide more context or set 'replace_all=True'."
            
            new_content = content.replace(old_string, new_string) if replace_all else content.replace(old_string, new_string, 1)
            
            with open(abs_path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            
            return f"Successfully edited {file_path}. Replaced {count if replace_all else 1} occurrence(s)."
        except Exception as e:
            return f"Error editing file: {str(e)}"

    def grep(self, query: str, pattern: str = "*"):
        """Search for a regex query in files matching a pattern."""
        try:
            cmd = ["grep", "-rnE", query, pattern]
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            return self._truncate(result.stdout if result.stdout else "No matches found.")
        except Exception as e:
            return f"Error running grep: {str(e)}"

    def glob(self, pattern: str):
        """Find file paths matching a glob pattern."""
        try:
            # Safety: Limit results to prevent crashes with large directory trees
            MAX_RESULTS = 1000
            
            # Warn about potentially dangerous patterns
            if pattern == "**/*" or pattern == "*" or pattern == "**":
                return f"Error: Pattern '{pattern}' is too broad and may match too many files. Please use a more specific pattern (e.g., 'src/**/*.py')."
            
            files = glob.glob(pattern, recursive=True)
            
            if not files:
                return "No files matched the pattern."
            
            # Limit results to prevent memory issues
            if len(files) > MAX_RESULTS:
                truncated = files[:MAX_RESULTS]
                result = "\n".join(truncated)
                result += f"\n... (Results truncated: showing {MAX_RESULTS} of {len(files)} matches. Use a more specific pattern to narrow results.)"
                return result
            
            # Truncate output if too long
            output = "\n".join(files)
            return self._truncate(output, max_length=50000)
            
        except MemoryError:
            return f"Error: Pattern '{pattern}' matched too many files and ran out of memory. Use a more specific pattern."
        except OSError as e:
            return f"Error accessing filesystem: {str(e)}"
        except Exception as e:
            return f"Error running glob: {str(e)}"

    def todo(self, todos: list):
        """Manage a todo list for the current session. Each todo should have a 'title' and 'status' (not-started, in-progress, completed)."""
        self.todos = todos
        res = "Current Todo List:\n"
        for i, t in enumerate(self.todos):
            status = t.get("status", "not-started")
            icon = "[ ]"
            if status == "in-progress":
                icon = "[/]"
            elif status == "completed":
                icon = "[x]"
            res += f"{i+1}. {icon} {t.get('title', 'No title')}\n"
        return res
    
    def _tool_todo(self, todos: list) -> ToolResult:
        """Tool wrapper for todo that returns both output and widget"""
        result = ToolResult()
        
        # Run operation synchronously
        output = self.todo(todos)
        result.set_output(output)
        
        # Create widget after operation completes
        if self.todos:
            widget = TodoListWidget(self.todos, title="Tasks")
            result.set_widget(widget)
        
        return result
    
    def _restore_todo(self, todos: list, tool_uuid: str = None) -> ToolResult:
        """Restore todo widget on chat loading"""
        result = ToolResult()
        output = self.ui_controller.get_tool_result_by_id(tool_uuid) if tool_uuid else None
        
        # Update internal state and create widget
        if todos:
            self.todos = todos
            widget = TodoListWidget(todos, title="Tasks")
            result.set_widget(widget)
        
        result.set_output(output)
        return result

    def get_tools(self) -> list:
        return [
            create_io_tool(
                name="read",
                description="Read a file from the local filesystem. Supports line range with line_offset and line_limit.",
                func=self.read,
                title="Read File",
                tools_group="Coding"
            ),
            create_io_tool(
                name="write",
                description="Create or overwrite a file with the specified content. Use sparingly, prefer 'edit'.",
                func=self.write,
                title="Write File",
                tools_group="Coding"
            ),
            create_io_tool(
                name="edit",
                description="Perform exact string replacement in a file. 'old_string' must be unique unless 'replace_all' is True.",
                func=self.edit,
                title="Edit File",
                tools_group="Coding"
            ),
            create_io_tool(
                name="grep",
                description="Search for a regex query in files. 'pattern' can be a glob like 'src/**/*.py'.",
                func=self.grep,
                title="Grep",
                tools_group="Coding"
            ),
            create_io_tool(
                name="glob",
                description="Find file paths matching a glob pattern.",
                func=self.glob,
                title="Glob",
                tools_group="Coding"
            ),
            Tool(
                name="todo",
                description="""Update the session's todo list. 
                Arguments:
                - todos: list of dicts. Each dict must have:
                    - title: Concise description of the task.
                    - status: 'not-started', 'in-progress', or 'completed'.""",
                func=self._tool_todo,
                title="Todo List",
                restore_func=self._restore_todo,
                tools_group="Coding"
            )
        ]



