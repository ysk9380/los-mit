import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./app";
import "./styles.css";

async function start() {
  if (import.meta.env.MODE === "mock") {
    // mock mode: MSW answers /api requests in the browser, so screens run without the backend
    const { worker } = await import("./mocks/browser");
    // page loads and assets pass through; an /api request with no mock handler is an error, so a gap cannot hide
    await worker.start({
      onUnhandledFrame: ({ frame, defaults }) => {
        const url = (frame.data as { request?: Request }).request?.url;
        if (url && new URL(url).pathname.startsWith("/api/")) defaults.error();
        else frame.passthrough();
      },
    });
  }
  createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </React.StrictMode>,
  );
}
void start();
