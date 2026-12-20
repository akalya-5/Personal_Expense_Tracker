
document.addEventListener("DOMContentLoaded", function () {

    // Automatically hide notification messages
    const alerts = document.querySelectorAll(".alert");

    alerts.forEach(function (alert) {
        if (!alert.classList.contains("error")) {
            setTimeout(function () {
                alert.style.display = "none";
            }, 4000);
        }
    });

    // Confirm before deleting expenses
    const deleteForms = document.querySelectorAll(
        'form[action*="delete-expense"]'
    );

    deleteForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const confirmed = confirm(
                "Are you sure you want to delete this expense?"
            );

            if (!confirmed) {
                event.preventDefault();
            }
        });
    });

});
