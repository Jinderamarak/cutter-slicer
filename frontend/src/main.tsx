import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import i18n from "./i18n/i18n";
import "./styles/index.css";

const markLanguage = () => {
  document.documentElement.lang = i18n.language;
};
markLanguage();
i18n.on("languageChanged", markLanguage);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
