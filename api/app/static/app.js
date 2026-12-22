"use strict";

const STEPS = ["UPLOADED", "QUEUED", "PROCESSING", "COMPLETED"];
const POLL = 1500;
const LIST = 4000;
const $ = (id) => document.getElementById(id);

let selected = null;
let pollTimer = null;
let currentText = "";
let currentName = "document";
let toastTimer = null;

async function api(path, options) {
  let response;

  try {
    response = await fetch(path, options);
  } catch (_) {
    throw new Error("The API is not reachable.");
  }

  let data = null;

  try {
    data = await response.json();
  } catch (_) {
    // Keep the response status as the fallback error.
  }

  if (!response.ok) {
    const error = new Error(
      data && typeof data.detail === "string"
        ? data.detail
        : `Request failed (${response.status}).`,
    );
    error.status = response.status;
    throw error;
  }

  return data;
}

function connection(ok, text) {
  const element = $("connection");
  element.className = `connection ${ok ? "online" : "offline"}`;
  $("connectionText").textContent = text;
}

async function health() {
  try {
    const data = await api("/health");
    connection(true, `API · v${data.version}`);
  } catch (_) {
    connection(false, "API offline");
  }
}

function setStatus(text, kind = "") {
  $("status").textContent = text;
  $("status").className = `status${kind ? ` ${kind}` : ""}`;
}

function toast(text) {
  $("toast").textContent = text;
  $("toast").classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("toast").classList.remove("visible"), 2600);
}

function date(value) {
  const parsed = new Date(value);

  return Number.isNaN(parsed)
    ? "Upload date unavailable"
    : parsed.toLocaleString([], {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
}

function badge(element, status) {
  element.textContent = status;
  element.className = `badge ${status}`;
}

function theme() {
  const stored = localStorage.getItem("docuscan-theme");

  return stored
    || (matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light");
}

function applyTheme(themeName) {
  document.documentElement.dataset.theme = themeName;
  localStorage.setItem("docuscan-theme", themeName);
  $("theme").setAttribute(
    "aria-label",
    `Switch to ${themeName === "dark" ? "light" : "dark"} mode`,
  );
  $("themeIcon").textContent = themeName === "dark" ? "☀" : "☾";
  document.querySelector('meta[name="theme-color"]').content
    = themeName === "dark" ? "#101511" : "#f4f6f2";
}

$("theme").onclick = () => {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
};
applyTheme(theme());

function render(documentData) {
  $("empty").hidden = true;
  $("view").classList.add("visible");
  $("resultName").textContent = documentData.filename;
  $("resultDate").textContent = `Uploaded ${date(documentData.created_at)}`;
  badge($("detailBadge"), documentData.status);

  const failed = documentData.status === "FAILED";
  const index = STEPS.indexOf(documentData.status);

  document.querySelectorAll("#progress li").forEach((item, itemIndex) => {
    item.className = "";

    if (!failed && itemIndex < index) {
      item.classList.add("done");
    }

    if (!failed && itemIndex === index) {
      item.classList.add("current");
    }

    if (documentData.status === "COMPLETED") {
      item.classList.add("done");
    }
  });

  $("error").hidden = !failed;
  $("error").textContent = failed
    ? `Processing failed: ${documentData.error_message || "Unknown error"}`
    : "";

  if (documentData.status === "COMPLETED") {
    $("processing").hidden = true;
    $("textSection").classList.add("visible");
  } else {
    $("textSection").classList.remove("visible");
    $("processing").hidden = failed;

    $("processingLabel").textContent = documentData.status === "QUEUED"
      ? "Waiting for a worker…"
      : documentData.status === "PROCESSING"
        ? "Reading and recognizing text…"
        : "Preparing document…";
  }
}

async function loadText(id) {
  const data = await api(`/documents/${id}/text`);

  if (id !== selected) {
    return;
  }

  currentText = data.text || "";
  currentName = (data.filename || "document").replace(/\.pdf$/i, "") || "document";
  $("textOutput").textContent
    = currentText || "No text was found in this document.";
  $("textSection").classList.add("visible");
}

async function poll() {
  const id = selected;

  if (!id) {
    return;
  }

  let repeat = true;

  try {
    const documentData = await api(`/documents/${id}`);

    if (id !== selected) {
      return;
    }

    render(documentData);

    if (documentData.status === "COMPLETED" || documentData.status === "FAILED") {
      repeat = false;

      if (documentData.status === "COMPLETED") {
        await loadText(id);
      }
    }
  } catch (error) {
    if (error.status === 404) {
      repeat = false;
      setStatus("This document no longer exists.", "error");
    }
  }

  if (repeat && id === selected) {
    pollTimer = setTimeout(poll, POLL);
  }

  refreshList();
}

function select(id) {
  selected = id;
  currentText = "";
  clearTimeout(pollTimer);
  $("textSection").classList.remove("visible");
  $("error").hidden = true;
  poll();
}

async function refreshList() {
  if (document.visibilityState === "hidden") {
    return;
  }

  try {
    const documents = await api("/documents?limit=50");
    const list = $("list");

    $("count").textContent = documents.length;
    list.replaceChildren();

    if (!documents.length) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = "No documents uploaded yet";
      list.appendChild(empty);
      return;
    }

    documents.forEach((documentData) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className
        = `doc${documentData.id === selected ? " selected" : ""}`;

      const icon = document.createElement("span");
      icon.className = "doc-icon";
      icon.textContent = "PDF";

      const copy = document.createElement("span");
      copy.className = "doc-copy";

      const name = document.createElement("span");
      name.className = "doc-name";
      name.textContent = documentData.filename;

      const dateElement = document.createElement("span");
      dateElement.className = "doc-date";
      dateElement.textContent = date(documentData.created_at);

      copy.append(name, dateElement);

      const status = document.createElement("span");
      badge(status, documentData.status);

      button.append(icon, copy, status);
      button.onclick = () => select(documentData.id);
      list.appendChild(button);
    });
  } catch (_) {
    // The list will retry on the next refresh interval.
  }
}

$("uploadForm").onsubmit = async (event) => {
  event.preventDefault();

  const file = $("file").files[0];

  if (!file) {
    setStatus("Choose a PDF file first.", "error");
    toast("Choose a PDF file first");
    return;
  }

  if (!file.name.toLowerCase().endsWith(".pdf")) {
    setStatus("Only PDF files are accepted.", "error");
    toast("Please select a PDF file");
    return;
  }

  const button = $("uploadButton");
  button.disabled = true;
  button.querySelector("span").textContent = "Uploading…";
  setStatus("Uploading and creating your OCR job…");

  try {
    const body = new FormData();
    body.append("file", file);

    const documentData = await api("/documents", {
      method: "POST",
      body,
    });

    $("file").value = "";
    $("chip").classList.remove("visible");
    $("chip").textContent = "";
    setStatus("Upload complete. OCR is in progress.", "success");
    toast("Document uploaded successfully");
    select(documentData.id);
  } catch (error) {
    setStatus(error.message, "error");
    toast(error.message);
  } finally {
    button.disabled = false;
    button.querySelector("span").textContent = "Extract text";
    refreshList();
  }
};

const drop = $("drop");

["dragenter", "dragover"].forEach((eventName) => {
  drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.add("over");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.remove("over");
  });
});

drop.addEventListener("drop", (event) => {
  if (!event.dataTransfer.files.length) {
    return;
  }

  $("file").files = event.dataTransfer.files;
  $("chip").textContent = event.dataTransfer.files[0].name;
  $("chip").classList.add("visible");
  setStatus("PDF ready to process");
});

$("file").onchange = (event) => {
  const file = event.target.files[0];

  if (!file) {
    return;
  }

  $("chip").textContent = file.name;
  $("chip").classList.add("visible");
  setStatus("PDF ready to process");
};

$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(currentText);
    toast("Text copied to clipboard");
  } catch (_) {
    toast("Could not access the clipboard");
  }
};

$("download").onclick = () => {
  const url = URL.createObjectURL(
    new Blob([currentText], { type: "text/plain;charset=utf-8" }),
  );
  const anchor = document.createElement("a");

  anchor.href = url;
  anchor.download = `${currentName}.txt`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
  toast("Text download started");
};

health();
refreshList();
setInterval(health, LIST);
setInterval(refreshList, LIST);

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    refreshList();
  }
});
