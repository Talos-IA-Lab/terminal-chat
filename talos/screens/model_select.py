from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Label, ListItem, ListView


class ModelSelectScreen(Screen):
    CSS = """
    Screen {
        align: center middle;
    }

    #container {
        width: 60;
        height: auto;
        border: round $primary;
        padding: 1 2;
    }

    #title {
        text-align: center;
        text-style: bold;
        color: $accent;
        margin-bottom: 1;
    }

    #subtitle {
        text-align: center;
        color: $text-muted;
        margin-bottom: 1;
    }

    ListView {
        height: auto;
        max-height: 20;
        border: solid $surface;
    }

    ListItem {
        padding: 0 1;
    }

    ListItem:hover, ListItem.--highlight {
        background: $accent 20%;
        color: $text;
    }

    #hint {
        text-align: center;
        color: $text-muted;
        margin-top: 1;
    }
    """

    BINDINGS = [
        Binding("enter", "select", "Select model"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, models: list[str]):
        super().__init__()
        self.models = models
        self.selected_model = models[0] if models else None

    def compose(self) -> ComposeResult:
        with Vertical(id="container"):
            yield Label("🤖 💬  Talos Terminal Chat", id="title")
            yield Label("Select a model to start chatting", id="subtitle")
            yield ListView(
                *[
                    ListItem(Label(
                        f"{'★ ' if m == self.selected_model else '  '}{m}"
                    ), id=f"model-{i}")
                    for i, m in enumerate(self.models)
                ],
                id="model-list"
            )
            yield Label("↑↓ Navigate   Enter Select   Q Quit", id="hint")

    def on_mount(self) -> None:
        self.query_one(ListView).focus()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        from talos.screens.chat import ChatScreen
        index = int(event.item.id.split("-")[1])
        self.selected_model = self.models[index]
        self.app.push_screen(ChatScreen(self.selected_model))

    def action_select(self) -> None:
        from talos.screens.chat import ChatScreen
        lv = self.query_one(ListView)
        if lv.highlighted_child is not None:
            index = int(lv.highlighted_child.id.split("-")[1])
            self.selected_model = self.models[index]
        if self.selected_model:
            self.app.push_screen(ChatScreen(self.selected_model))

    def action_quit(self) -> None:
        self.app.exit()
