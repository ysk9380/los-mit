import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { App } from "../src/app";

export function renderApp(path = "/") {
  return { user: userEvent.setup(), ...render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>) };
}
