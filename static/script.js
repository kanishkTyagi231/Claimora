const getStartedButton = document.getElementById("getStarted");
const loginForm = document.getElementById("loginForm");
const signupForm = document.getElementById("signupForm");

if (getStartedButton) {
    getStartedButton.addEventListener("click", function () {
        window.location.href = "/login";
    });
}

const newRegistrationButton = document.getElementById("newRegistration");

if (newRegistrationButton) {
    newRegistrationButton.addEventListener("click", function () {
        window.location.href = "/upload";
    });
}

const invoiceInput = document.getElementById("invoice");
const fileName = document.getElementById("fileName");

if (invoiceInput && fileName) {
    invoiceInput.addEventListener("change", function () {
        if (invoiceInput.files.length > 0) {
            fileName.textContent = invoiceInput.files[0].name;
        } else {
            fileName.textContent = "No invoice selected";
        }
    });
}


const uploadForm = document.getElementById("uploadForm");


if (uploadForm) {
    uploadForm.addEventListener("submit", function (event) {
        const invoiceInput = document.getElementById("invoice");

        if (!invoiceInput.files.length) {
            event.preventDefault();
            alert("Please select an invoice first.");
        }

        
    });
}



const reviewFileName = document.getElementById("reviewFileName");

if (reviewFileName) {
    reviewFileName.textContent =
        sessionStorage.getItem("invoiceName") || "No invoice selected";
}

const purchaseDateInput = document.getElementById("purchaseDate");
const warrantyMonthsInput = document.getElementById("warrantyMonths");
const expiryDate = document.getElementById("expiryDate");

function updateExpiryDate() {
    if (!purchaseDateInput || !warrantyMonthsInput || !expiryDate) {
        return;
    }

    const purchaseDate = purchaseDateInput.value;
    const months = Number(warrantyMonthsInput.value);

    if (!purchaseDate || !months || months < 1) {
        expiryDate.textContent = "Expiry date will appear here.";
        return;
    }

    const date = new Date(purchaseDate + "T12:00:00");
    const originalDay = date.getDate();

    date.setDate(1);
    date.setMonth(date.getMonth() + months);

    const lastDay = new Date(
        date.getFullYear(),
        date.getMonth() + 1,
        0
    ).getDate();

    date.setDate(Math.min(originalDay, lastDay));

    expiryDate.textContent =
        "Estimated expiry date: " + date.toLocaleDateString("en-IN");
}

if (purchaseDateInput && warrantyMonthsInput) {
    purchaseDateInput.addEventListener("change", updateExpiryDate);
    warrantyMonthsInput.addEventListener("input", updateExpiryDate);
    updateExpiryDate();
}

const invoiceImage = document.getElementById("invoiceImage");
const invoiceFrame = document.getElementById("invoiceFrame");
const zoomLevel = document.getElementById("zoomLevel");
const zoomIn = document.getElementById("zoomIn");
const zoomOut = document.getElementById("zoomOut");
const zoomReset = document.getElementById("zoomReset");

let invoiceZoom = 1;

function updateInvoiceZoom() {
    zoomLevel.textContent = `${Math.round(invoiceZoom * 100)}%`;

    
    if (invoiceImage) {
        invoiceImage.style.width = `${invoiceZoom * 100}%`;
        invoiceImage.style.minWidth = "0";
        invoiceImage.style.height = "auto";
    }


    if (invoiceFrame) {
        invoiceFrame.style.width = `${invoiceZoom * 100}%`;
        invoiceFrame.style.height = `${invoiceZoom * 100}%`;
    }
}

if (zoomIn && zoomOut && zoomReset) {
    zoomIn.addEventListener("click", () => {
        invoiceZoom = Math.min(2, invoiceZoom + 0.1);
        updateInvoiceZoom();
    });

    zoomOut.addEventListener("click", () => {
        invoiceZoom = Math.max(0.5, invoiceZoom - 0.1);
        updateInvoiceZoom();
    });

    zoomReset.addEventListener("click", () => {
        invoiceZoom = 1;
        updateInvoiceZoom();
    });
}
