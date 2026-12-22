export function createPanels(container) {
  const panels = new Map();
  const listeners = [];
  let current = null;

  const notify = () => listeners.forEach((fn) => fn(current));

  const api = {
    register(name, el) {
      el.hidden = true;
      container.append(el);
      panels.set(name, el);
    },
    show(name) {
      for (const [key, el] of panels) el.hidden = key !== name;
      current = name;
      container.classList.remove("collapsed");
      container.hidden = false;
      container.dataset.panel = name;
      notify();
    },
    hide(name) {
      const el = panels.get(name);
      if (!el || el.hidden) return;
      el.hidden = true;
      if (current === name) {
        current = null;
        container.hidden = true;
        delete container.dataset.panel;
      }
      notify();
    },
    isVisible: (name) => panels.get(name)?.hidden === false,
    current: () => current,
    onChange: (fn) => listeners.push(fn),
  };
  container.hidden = true;
  return api;
}
