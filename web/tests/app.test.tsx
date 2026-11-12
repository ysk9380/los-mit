import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { App } from "../src/app";

const routes: [string, RegExp][] = [
  ["/", /loss mitigation demo/i],
  ["/borrower", /ask for help with your mortgage/i],
  ["/borrower/apply", /hardship request/i],
  ["/borrower/case/LM-1", /your case/i],
  ["/reviewer", /^cases$/i],
  ["/reviewer/case/LM-1", /case LM-1/i],
];

test.each(routes)("route %s renders and the synthetic-data banner is on the page", (path, heading) => {
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
  expect(screen.getByRole("heading", { name: heading })).toBeInTheDocument();
  expect(screen.getByRole("note")).toHaveTextContent(/synthetic data/i);
  expect(screen.getByRole("note")).toHaveTextContent(/not authenticated/i);
});

test("an unknown route says so", () => {
  render(<MemoryRouter initialEntries={["/nope"]}><App /></MemoryRouter>);
  expect(screen.getByText(/does not exist/i)).toBeInTheDocument();
});
