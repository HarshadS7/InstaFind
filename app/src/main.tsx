import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { initGlass } from "./glass";

initGlass();

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
