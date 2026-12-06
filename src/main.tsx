import React from "react";
import ReactDOM from "react-dom/client";
import { RouterProvider } from "@tanstack/react-router";
import { QueryClientProvider } from "@tanstack/react-query";
import { getRouter } from "./router";
import { ThemeProvider } from "./lib/theme";
import { AuthProvider } from "./lib/auth";
import { SourceModeProvider } from "./lib/source-mode";
import { Toaster } from "./components/ui/sonner";
import "./styles.css";

const router = getRouter();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={router.options.context.queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <SourceModeProvider>
            <RouterProvider router={router} />
            <Toaster richColors position="top-right" />
          </SourceModeProvider>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  </React.StrictMode>,
);
