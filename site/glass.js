// Bends what shows through the edge of each .lens pane, like the app's own glass. The bend is an SVG
// displacement map drawn to fit the pane. Only Chromium can use one behind an element; other browsers
// keep the plain blur from style.css.
(() => {
  if (!navigator.userAgentData) return;

  const RIM = 26; // how far in from the edge the glass curves, in pixels
  const BEND = 60; // how far the edge moves the picture, in pixels
  const SVG = "http://www.w3.org/2000/svg";

  // Red and green hold the sideways and vertical shift of each pixel; 128 is none.
  const drawMap = (width, height, radius) => {
    const canvas = Object.assign(document.createElement("canvas"), { width, height });
    const context = canvas.getContext("2d");
    const image = context.createImageData(width, height);
    for (let y = 0, i = 0; y < height; y++) {
      for (let x = 0; x < width; x++, i += 4) {
        const px = x + 0.5 - width / 2;
        const py = y + 0.5 - height / 2;
        const qx = Math.abs(px) - width / 2 + radius;
        const qy = Math.abs(py) - height / 2 + radius;
        const outside = Math.hypot(Math.max(qx, 0), Math.max(qy, 0));
        const depth = radius - outside - Math.min(Math.max(qx, qy), 0);
        const curve = Math.min(Math.max(1 - depth / RIM, 0), 1) ** 2.2;
        const nx = outside ? Math.max(qx, 0) / outside : +(qx > qy);
        const ny = outside ? Math.max(qy, 0) / outside : +(qy >= qx);
        image.data[i] = 128 - Math.sign(px) * nx * curve * 127;
        image.data[i + 1] = 128 - Math.sign(py) * ny * curve * 127;
        image.data[i + 2] = 128;
        image.data[i + 3] = 255;
      }
    }
    context.putImageData(image, 0, 0);
    return canvas.toDataURL();
  };

  const add = (parent, name, attributes) => {
    const node = document.createElementNS(SVG, name);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    return parent.appendChild(node);
  };

  const defs = add(document.body, "svg", { width: 0, height: 0, style: "position:absolute", "aria-hidden": true });
  document.querySelectorAll(".lens").forEach((pane, i) => {
    const filter = add(defs, "filter", { id: `lens-${i}`, x: 0, y: 0, width: "100%", height: "100%", "color-interpolation-filters": "sRGB" });
    const map = add(filter, "feImage", { result: "map", x: 0, y: 0, preserveAspectRatio: "none" });
    add(filter, "feDisplacementMap", { in: "SourceGraphic", in2: "map", scale: BEND, xChannelSelector: "R", yChannelSelector: "G" });
    new ResizeObserver(() => {
      const { offsetWidth: width, offsetHeight: height } = pane;
      const radius = Math.min(parseFloat(getComputedStyle(pane).borderRadius), height / 2);
      map.setAttribute("width", width);
      map.setAttribute("height", height);
      map.setAttribute("href", drawMap(width, height, radius));
    }).observe(pane);
    pane.style.setProperty("--lens", `blur(calc(var(--blur) * 0.5)) url(#lens-${i})`);
  });
})();
