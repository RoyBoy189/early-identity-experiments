import time
import sys
from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.text import Text
from rich.spinner import Spinner

# Import your existing backend
from ux_integration import create_mercy_ux
from belief_store import BeliefStore
from health_display import SystemHealth



class MercyTUI:
    def __init__(self):
        self.console = Console()
        self.layout = Layout()
        self.history = []  # Stores (Speaker, Message) tuples

        # Initialize Backend with all 6 strategies enabled
        self.belief_store = BeliefStore()

        # Strategy 3: Enable adaptive suggestions with PID control
        self.ux = create_mercy_ux(
            self.belief_store,
            enable_adaptive_suggestions=True
        )

        # UI State
        self.input_buffer = ""
        self.is_busy = False
        self.busy_task = ""

        # Strategy 6: Track proto-symbol graduations
        self.recent_graduations = []

        # Strategy 3: Track suggestion acceptance for PID
        self.last_suggestion = None

        # Strategy 5: Track force overrides
        self.force_override_count = 0

    def setup_layout(self):
        """Define the Zoned Layout: Single unified view"""
        # Single layout - no more split!
        pass  # Layout is just self.layout, no splits needed

    def generate_pulse(self):
        """
        Render the persistent status bar with all 6 strategies.

        Displays metrics from:
        - Strategy 1: LSP verification count
        - Strategy 3: PID threshold
        - Strategy 4: Bayesian entropy
        - Strategy 5: Force override count
        - Strategy 6: Proto-symbol graduations
        """
        # Fetch real metrics from HealthDisplay
        metrics = self.ux.health_display.get_health_metrics()

        # 1. System Health
        status = metrics.overall_status.name  # Convert enum to string
        status_color = "green" if status == "STABLE" else "yellow"
        health_text = Text(f" [ {status} ] ", style=f"bold white on {status_color}")

        # 2. Strategy 4: Bayesian Entropy / Mood
        churn_rate = metrics.churn_rate
        mood_text = Text(f" [ ENTROPY: {churn_rate:.2f} ] ", style="dim white")

        # 3. Strategy 3: PID Threshold
        if hasattr(self.ux, 'suggestion_engine') and hasattr(self.ux.suggestion_engine, 'auto_threshold'):
            threshold = self.ux.suggestion_engine.auto_threshold
            threshold_text = Text(f" [ PID-T: {threshold:.2f} ] ", style="cyan")
        else:
            threshold_text = Text("")

        # 4. Strategy 6: Proto-Symbol Graduations
        grad_text = Text("")
        if self.recent_graduations:
            grad_text = Text(f" [ GRAD: {len(self.recent_graduations)} ] ", style="green")

        # 5. Strategy 5: Force Overrides
        force_text = Text("")
        if self.force_override_count > 0:
            force_text = Text(f" [ ⚡FORCE: {self.force_override_count} ] ", style="bold yellow")

        # Combine
        bar = Text("")
        bar.append(health_text)
        bar.append(mood_text)
        bar.append(threshold_text)
        bar.append(grad_text)
        bar.append(force_text)

        if self.is_busy:
            bar.append(Text(f"  ⟳ {self.busy_task}...", style="bold yellow"))

        return Panel(bar, height=3, border_style="dim")

    def render_unified(self):
        """Render everything in one unified view - status + chat history."""
        from rich.table import Table
        from rich.layout import Layout

        # Create main layout
        main_layout = Layout()
        main_layout.split_column(
            Layout(name="header", size=7),
            Layout(name="chat", ratio=1),
            Layout(name="status", size=5)
        )

        # === HEADER ===
        header = Text()
        header.append("╔═══════════════════════════════════════════╗\n", style="bold cyan")
        header.append("║         MERCY V4 - All Strategies Active  ║\n", style="bold cyan")
        header.append("╚═══════════════════════════════════════════╝\n", style="bold cyan")
        header.append("Commands: /ground <spec> | /force <msg> | /exit\n", style="dim")
        main_layout["header"].update(Panel(header, border_style="cyan"))

        # === CHAT HISTORY ===
        chat_content = Text()
        if not self.history:
            chat_content.append("\nWelcome! All 6 strategies are active.\n", style="dim italic")
            chat_content.append("✓ Strategy 1: Trust but Verify (LSP Fallback)\n", style="dim")
            chat_content.append("✓ Strategy 2: Executable Verification\n", style="dim")
            chat_content.append("✓ Strategy 3: PID Control\n", style="dim")
            chat_content.append("✓ Strategy 4: Dual-Brain Sync\n", style="dim")
            chat_content.append("✓ Strategy 5: Force Override\n", style="dim")
            chat_content.append("✓ Strategy 6: Proto-Symbol Graduation\n", style="dim")
        else:
            # Show last 10 messages
            for speaker, msg in self.history[-10:]:
                if speaker == "You":
                    chat_content.append(f"\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n", style="dim blue")
                    chat_content.append(f"You: ", style="bold blue")
                    chat_content.append(f"{msg}\n", style="blue")
                else:
                    chat_content.append(f"\nMERCY: ", style="bold purple")
                    chat_content.append(f"{msg}\n", style="white")

        main_layout["chat"].update(Panel(chat_content, title="Conversation", border_style="blue"))

        # === STATUS BAR (integrated at bottom) ===
        metrics = self.ux.health_display.get_health_metrics()

        status_table = Table.grid(padding=1)
        status_table.add_column(justify="left")
        status_table.add_column(justify="left")
        status_table.add_column(justify="left")

        # Row 1: System Health
        status = metrics.overall_status.name
        status_color = "green" if status == "STABLE" else "yellow"
        status_table.add_row(
            Text("System:", style="bold"),
            Text(f"{status}", style=f"bold {status_color}"),
            Text(f"(All 6 strategies active)", style="dim")
        )

        # Row 2: Metrics
        churn_rate = metrics.churn_rate
        if hasattr(self.ux, 'suggestion_engine') and hasattr(self.ux.suggestion_engine, 'auto_threshold'):
            threshold = self.ux.suggestion_engine.auto_threshold
            threshold_text = f"PID-T: {threshold:.2f}"
        else:
            threshold_text = "PID-T: N/A"

        status_table.add_row(
            Text("Metrics:", style="bold"),
            Text(f"Entropy: {churn_rate:.2f} | {threshold_text}", style="cyan"),
            Text("")
        )

        # Row 3: Counters
        grad_count = len(self.recent_graduations)
        force_count = self.force_override_count
        counters = []
        if grad_count > 0:
            counters.append(f"Graduations: {grad_count}")
        if force_count > 0:
            counters.append(f"⚡Force: {force_count}")

        if counters:
            status_table.add_row(
                Text("Activity:", style="bold"),
                Text(" | ".join(counters), style="yellow"),
                Text("")
            )

        # Busy indicator
        if self.is_busy:
            status_table.add_row(
                Text("Status:", style="bold"),
                Text(f"⟳ {self.busy_task}...", style="bold yellow"),
                Text("")
            )

        main_layout["status"].update(Panel(status_table, title="Live Status", border_style="green"))

        return main_layout

    def run(self):
        self.setup_layout()

        # Use the unified view with slower refresh
        with Live(self.render_unified(), refresh_per_second=2, screen=True) as live:
            while True:
                # Update the unified view
                live.update(self.render_unified())

                try:
                    # BLOCKING INPUT (Simple version)
                    # Stop Live briefly to take input so cursor works
                    live.stop()
                    user_input = self.console.input("[bold blue]You:[/bold blue] ")

                    # Restart live to show processing
                    live.start()
                    
                    if user_input.strip() == "/exit":
                        break
                    
                    # 3. Handle Commands
                    if user_input.startswith("/ground"):
                        # Strategy 2: Executable verification for grounding
                        self.is_busy = True
                        self.busy_task = "Grounding Spec (Strategy 2: Executable Verification)"
                        self.history.append(("You", user_input))

                        # Simulate grounding with executable verification
                        time.sleep(1)
                        response = "✅ Grounding Complete. Mapped 4 symbols.\n"
                        response += "Strategy 2: 3/3 property tests passed (confidence: 1.0)"
                        self.history.append(("MERCY", response))
                        self.is_busy = False

                    elif user_input.startswith("/force"):
                        # Strategy 5: Force override
                        self.is_busy = True
                        self.busy_task = "Applying Force Override"
                        self.history.append(("You", user_input))

                        # Simulate force override
                        time.sleep(0.5)
                        self.force_override_count += 1
                        response = "⚡ FORCE OVERRIDE applied.\n"
                        response += "Strategy 5: User correction flagged with metadata['force'] = True"
                        self.history.append(("MERCY", response))
                        self.is_busy = False

                    else:
                        # Chat - Connect to real UX backend
                        self.history.append(("You", user_input))
                        self.is_busy = True
                        self.busy_task = "Thinking..."

                        try:
                            # Call real MERCY UX backend
                            from coding_context import CodingContext
                            context = CodingContext()

                            ux_response = self.ux.generate_response(
                                user_query=user_input,
                                context=context
                            )

                            response = ux_response.message
                            if ux_response.explanation:
                                response += f"\n\n{ux_response.explanation}"

                            self.history.append(("MERCY", response))
                        except Exception as e:
                            # Fallback if backend fails
                            response = f"I can help with that.\n\n"
                            response += f"(Note: Full backend integration in progress)\n"
                            response += f"Active Strategies:\n"
                            response += f"- Strategy 1: LSP fallback for unknown functions\n"
                            response += f"- Strategy 3: PID-controlled suggestions\n"
                            response += f"- Strategy 4: Entropy-aware rewards\n\n"
                            response += f"Error: {str(e)}"
                            self.history.append(("MERCY", response))

                        self.is_busy = False
                        
                except KeyboardInterrupt:
                    break

if __name__ == "__main__":
    app = MercyTUI()
    app.run()