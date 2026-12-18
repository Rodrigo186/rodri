// Aplica el tema guardado antes de pintar (evita parpadeo).
(function () { try { var t = localStorage.getItem("rim-theme"); if (!t) t = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"; document.documentElement.setAttribute("data-theme", t); } catch (e) {} })();
