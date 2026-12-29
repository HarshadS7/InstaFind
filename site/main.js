(() => {
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  // Fills a group with one button per label; the pressed one is marked. Returns the function that marks it.
  const addPicks = (id, labels, onPick) => {
    const group = document.getElementById(id);
    const press = (index) => [...group.children].forEach((button, i) => button.setAttribute("aria-pressed", i === index));
    labels.forEach((label, i) => {
      const button = Object.assign(document.createElement("button"), { type: "button", textContent: label });
      button.addEventListener("click", () => {
        press(i);
        onPick(i);
      });
      group.append(button);
    });
    return press;
  };

  // The outline that draws the name in the headline, one tspan per letter.
  if (!reduceMotion) {
    const name = document.querySelector(".draw");
    const letters = [...name.textContent].map((letter, i) => `<tspan style="--i:${i}">${letter}</tspan>`);
    name.insertAdjacentHTML("afterbegin", `<svg aria-hidden="true"><text y="1">${letters.join("")}</text></svg>`);
  }

  // The dark button is the one for the visitor's computer; the page starts with Windows.
  if (/Mac/.test(navigator.userAgent)) {
    document.querySelectorAll(".downloads .button").forEach((button) => button.classList.toggle("alt"));
  }

  // Version and sizes under the download buttons. The links themselves work without this.
  fetch("https://api.github.com/repos/HarshadS7/InstaFind/releases/latest")
    .then((response) => (response.ok ? response.json() : Promise.reject()))
    .then(({ tag_name, assets }) => {
      const sizes = [["Windows", ".exe"], ["Mac", ".dmg"]].flatMap(([system, ending]) => {
        const file = assets.find((asset) => asset.name.endsWith(ending));
        return file ? `${system} ${Math.round(file.size / 1e6)}\u00a0MB` : [];
      });
      document.getElementById("release").textContent = ` · ${[tag_name, ...sizes].join(" · ")}`;
    })
    .catch(() => {});

  // The demo: types a search, shows its results, then opens the first. Left alone, it moves on to the next.
  const appWindow = document.querySelector(".window");
  const query = document.getElementById("query");
  const examples = [...document.querySelectorAll(".example")];
  const show = (state) => (appWindow.className = `window glass lens ${state}`);
  let run = 0;
  const play = async (index, auto) => {
    const mine = ++run;
    const text = examples[index].dataset.query;
    pressExample(index);
    show("typing");
    examples.forEach((example, i) => example.classList.toggle("on", i === index));
    for (let length = reduceMotion ? text.length : 1; length <= text.length; length++) {
      query.textContent = text.slice(0, length);
      await pause(34);
      if (mine !== run) return;
    }
    for (const [state, ms] of [["", 1900], ["pressing", 220], ["reading", 4200]]) {
      show(state);
      await pause(ms);
      if (mine !== run) return;
    }
    if (auto) play((index + 1) % examples.length, true);
  };
  const pressExample = addPicks("examples", examples.map((example) => example.dataset.query), (i) => play(i, false));
  if (reduceMotion) pressExample(0);
  else play(0, true);

  // Four of the app's ready-made looks (app/src/lib/appearance.ts), applied to every pane here.
  const LOOKS = {
    Frosted: { tint: 0.4, blur: "14px", vivid: 1.5, round: "26px" },
    Clear: { tint: 0.16, blur: "3px", vivid: 1.3, round: "32px" },
    Vivid: { tint: 0.32, blur: "22px", vivid: 2.8, round: "26px" },
    Calm: { tint: 0.8, blur: "26px", vivid: 0.9, round: "22px" },
  };
  const looks = Object.values(LOOKS);
  addPicks("looks", Object.keys(LOOKS), (i) => {
    for (const [name, value] of Object.entries(looks[i])) document.documentElement.style.setProperty(`--${name}`, value);
  })(0);

  // Over the last stretch of scroll the page lifts off the footer underneath it.
  const PULL_DISTANCE = 500;
  const page = document.querySelector(".page");
  const pull = () => {
    const end = document.documentElement.scrollHeight - innerHeight;
    const distance = Math.min(PULL_DISTANCE, end);
    const amount = distance > 0 ? Math.min(Math.max((scrollY - end + distance) / distance, 0), 1) : 0;
    document.body.style.setProperty("--pull", amount);
    page.classList.toggle("pulling", amount > 0);
  };
  addEventListener("scroll", pull, { passive: true });
  addEventListener("resize", pull);
  pull();
})();
