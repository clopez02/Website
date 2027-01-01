// The requester's first prompt next to the new one, rewritten each time they
// submit answers, and shown again when a recorded run is replayed.
// A final prompt is { summary, points: [{ topic, text, guess }] }.

const PromptPair = (() => {
  const node = (tag, className, text) => {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text != null) el.textContent = text;
    return el;
  };

  function render(container, initial, final) {
    const before = node("div", "prompt-card");
    before.append(node("h4", "", "Your prompt"), node("p", "", initial));

    const after = node("div", "prompt-card final");
    after.append(node("h4", "", "How we understand it"), node("p", final.summary ? "" : "muted", final.summary || "Rewriting it with your answers…"));
    const list = node("ul", "prompt-points");
    for (const { topic, text, guess } of final.points) {
      const item = node("li", guess ? "guess" : "");
      item.append(node("strong", "", `${topic}: `), node("span", "", text));
      if (guess) item.append(node("span", "guess-tag", "our guess"));
      list.append(item);
    }
    after.append(list);
    container.replaceChildren(before, after);
    container.hidden = false;
  }

  return { render };
})();
