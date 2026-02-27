from openai import OpenAI
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.theme import Theme

custom_theme = Theme({
    "user": "bold cyan",
    "assistant": "bold green",
    "system": "dim italic",
})

console = Console(theme=custom_theme)
client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

MODEL = "qwen3.5:27b"
messages = []

def chat(user_input: str) -> str:
    messages.append({"role": "user", "content": user_input})

    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        stream=True,
    )

    console.print("\n[assistant]Assistant[/assistant]")
    full_response = ""

    with console.status("", spinner="dots"):
        chunks = []
        for chunk in response:
            delta = chunk.choices[0].delta.content or ""
            full_response += delta
            chunks.append(delta)

    console.print(Markdown(full_response))
    console.print()

    messages.append({"role": "assistant", "content": full_response})
    return full_response


def main():
    console.print(Panel.fit(
        "[bold]🦙 Ollama Terminal Chat[/bold]\n[system]Type 'exit' or 'quit' to leave. Type 'clear' to reset history.[/system]",
        border_style="green"
    ))
    console.print()

    while True:
        try:
            user_input = Prompt.ask("[user]You[/user]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[system]Goodbye![/system]")
            break

        if not user_input.strip():
            continue

        if user_input.lower() in ("exit", "quit"):
            console.print("[system]Goodbye![/system]")
            break

        if user_input.lower() == "clear":
            messages.clear()
            console.clear()
            console.print("[system]History cleared.[/system]\n")
            continue

        chat(user_input)


if __name__ == "__main__":
    main()
