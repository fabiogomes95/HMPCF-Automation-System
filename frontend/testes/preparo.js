// Preparo dos testes das telas: o que o jsdom não tem.
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

window.matchMedia ??= () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
window.print = () => {};

afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
