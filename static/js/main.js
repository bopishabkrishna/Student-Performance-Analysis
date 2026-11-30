/* Student Performance Analysis - small UI helpers (no libraries needed) */
document.addEventListener("DOMContentLoaded", function () {
    var $ = function (sel, root) { return (root || document).querySelector(sel); };
    var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

    /* 1. Mobile sidebar */
    var toggle = $(".nav-toggle");
    var scrim = $(".sidebar-scrim");
    var setNav = function (open) {
        document.body.classList.toggle("nav-open", open);
        if (toggle) toggle.setAttribute("aria-expanded", open ? "true" : "false");
    };
    if (toggle) toggle.addEventListener("click", function () { setNav(!document.body.classList.contains("nav-open")); });
    if (scrim) scrim.addEventListener("click", function () { setNav(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setNav(false); });
    // close dropdown when clicking elsewhere
    document.addEventListener("click", function (e) {
        $$("details.dropdown[open]").forEach(function (d) { if (!d.contains(e.target)) d.removeAttribute("open"); });
    });

    /* 2. Messages: close button + auto-hide for success */
    function hideAlert(el) {
        el.classList.add("hide");
        setTimeout(function () { el.remove(); }, 300);
    }
    $$(".alert").forEach(function (alertEl) {
        var btn = $(".alert-close", alertEl);
        if (btn) btn.addEventListener("click", function () { hideAlert(alertEl); });
        if (alertEl.classList.contains("alert-success")) setTimeout(function () { hideAlert(alertEl); }, 6000);
    });

    /* 3. Live table filter: <input data-filter-table="#table-id"> */
    $$("[data-filter-table]").forEach(function (input) {
        var table = $(input.getAttribute("data-filter-table"));
        if (!table) return;
        input.addEventListener("input", function () {
            var term = input.value.trim().toLowerCase();
            var shown = 0;
            $$("tbody tr", table).forEach(function (row) {
                if (row.classList.contains("no-match") || row.querySelector(".empty-row")) return;
                var match = row.textContent.toLowerCase().indexOf(term) !== -1;
                row.style.display = match ? "" : "none";
                if (match) shown++;
            });
            var msg = $(".no-match", table);
            if (!shown && term) {
                if (!msg) {
                    msg = document.createElement("tr");
                    msg.className = "no-match";
                    var cols = $$("thead th", table).length;
                    msg.innerHTML = '<td colspan="' + cols + '">No rows match your search.</td>';
                    $("tbody", table).appendChild(msg);
                }
            } else if (msg) { msg.remove(); }
        });
    });

    /* 4. Sortable tables: click a header */
    function cellValue(row, idx) {
        var cell = row.children[idx];
        if (!cell) return "";
        var v = cell.getAttribute("data-sort-value");
        if (v === null) v = cell.textContent.trim();
        var plain = v.split("/")[0].replace("%", "").trim();   // "85/100" -> 85, "72.5%" -> 72.5
        if (/^-?\d+(\.\d+)?$/.test(plain)) return parseFloat(plain);
        return v.toLowerCase();
    }
    $$("table.sortable").forEach(function (table) {
        $$("thead th", table).forEach(function (th, idx) {
            if (th.classList.contains("no-sort")) return;
            th.addEventListener("click", function () {
                var dir = th.classList.contains("sorted-asc") ? "desc" : "asc";
                $$("thead th", table).forEach(function (h) { h.classList.remove("sorted-asc", "sorted-desc"); });
                th.classList.add("sorted-" + dir);
                var tbody = $("tbody", table);
                var rows = $$("tr", tbody).filter(function (r) { return !r.querySelector(".empty-row") && !r.classList.contains("no-match"); });
                rows.sort(function (a, b) {
                    var x = cellValue(a, idx), y = cellValue(b, idx);
                    if (typeof x === "number" && typeof y === "number") return dir === "asc" ? x - y : y - x;
                    x = String(x); y = String(y);
                    return dir === "asc" ? x.localeCompare(y) : y.localeCompare(x);
                });
                rows.forEach(function (r) { tbody.appendChild(r); });
            });
        });
    });

    /* 5. Tabs */
    $$("[data-tabs]").forEach(function (box) {
        var buttons = $$(".tab-btn", box);
        function show(id) {
            buttons.forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-tab-target") === id); });
            $$(".tab-panel", box).forEach(function (p) { p.classList.toggle("active", p.id === id); });
            if (history.replaceState) history.replaceState(null, "", "#" + id);
        }
        buttons.forEach(function (b) { b.addEventListener("click", function () { show(b.getAttribute("data-tab-target")); }); });
        var wanted = location.hash.replace("#", "");
        if (wanted && $("#" + wanted, box)) show(wanted);
    });

    /* 6. Animated progress bars */
    setTimeout(function () {
        $$(".bar-fill[data-width]").forEach(function (el) {
            el.style.width = Math.max(0, Math.min(100, parseFloat(el.getAttribute("data-width")) || 0)) + "%";
        });
    }, 80);

    /* 7. Reload page when exam / date selector changes (loads saved values) */
    $$("[data-reload-param]").forEach(function (el) {
        el.addEventListener("change", function () {
            if (!el.value) return;
            var url = new URL(window.location.href);
            url.searchParams.set(el.getAttribute("data-reload-param"), el.value);
            window.location.href = url.toString();
        });
    });

    /* Filters in list toolbars apply as soon as they change */
    $$("select[data-autosubmit], input[data-autosubmit]").forEach(function (el) {
        el.addEventListener("change", function () { if (el.form) el.form.submit(); });
    });

    /* 8. Attendance form: mark all + live tally */
    var attForm = $("[data-attendance-form]");
    if (attForm) {
        var updateTally = function () {
            ["P", "L", "A"].forEach(function (code) {
                var n = $$('input[type=radio][value="' + code + '"]:checked', attForm).length;
                var out = $('[data-count="' + code + '"]', attForm);
                if (out) out.textContent = n;
            });
        };
        $$("[data-mark-all]", attForm).forEach(function (btn) {
            btn.addEventListener("click", function () {
                var code = btn.getAttribute("data-mark-all");
                $$('input[type=radio][value="' + code + '"]', attForm).forEach(function (r) { r.checked = true; });
                updateTally();
            });
        });
        attForm.addEventListener("change", updateTally);
        updateTally();
    }

    /* 9. Marks form: warn when a mark is above the maximum */
    var marksForm = $("[data-marks-form]");
    if (marksForm) {
        var maxInput = $('input[name="max_marks"]', marksForm);
        var inputs = $$(".mark-input", marksForm);
        var validate = function () {
            var max = parseFloat(maxInput.value);
            var bad = 0;
            inputs.forEach(function (inp) {
                var v = parseFloat(inp.value);
                var invalid = inp.value !== "" && (isNaN(v) || v < 0 || (!isNaN(max) && v > max));
                inp.classList.toggle("invalid", invalid);
                if (invalid) bad++;
            });
            return bad;
        };
        inputs.concat([maxInput]).forEach(function (el) { el.addEventListener("input", validate); });
        marksForm.addEventListener("submit", function (e) {
            if (validate()) {
                e.preventDefault();
                e.stopImmediatePropagation();
                alert("Some marks are negative or higher than the maximum. Please correct the red boxes.");
            }
        });
        validate();
    }

    /* 11. Dynamic student search: fetch() -> Django JSON endpoint, no page reload */
    var searchBox = $("#student-search");
    if (searchBox) {
        var sInput = $("#student-search-input");
        var sStatus = $("#student-search-status");
        var sWrap = $("#student-search-results");
        var sBody = $("tbody", sWrap);
        var sError = $("#student-search-error");
        var sErrorText = $(".search-error-text", sError);
        var sTimer = null, sController = null, sSeq = 0;

        var cell = function (tr, text) {
            var td = document.createElement("td");
            td.textContent = text;           // textContent => safe against HTML injection
            tr.appendChild(td);
            return td;
        };
        var pct = function (v) { return v === null || v === undefined ? "-" : v + "%"; };

        var showError = function (msg) {
            sWrap.hidden = true;
            sStatus.textContent = "";
            sErrorText.textContent = msg;
            sError.hidden = false;
        };

        var render = function (data) {
            sError.hidden = true;
            sBody.innerHTML = "";
            if (!data.query) {
                sWrap.hidden = true;
                sStatus.textContent = "Start typing to search for a student.";
                return;
            }
            if (!data.results.length) {
                sWrap.hidden = true;
                sStatus.textContent = 'No students found matching \u201c' + data.query + '\u201d. Check the spelling or try a shorter name or roll number.';
                return;
            }
            data.results.forEach(function (s) {
                var tr = document.createElement("tr");
                var td = cell(tr, "");
                var a = document.createElement("a");
                a.href = s.detail_url;
                a.textContent = s.roll_no;
                td.appendChild(a);
                cell(tr, s.name);
                cell(tr, s.department);
                cell(tr, s.semester);
                var st = cell(tr, "");
                var badge = document.createElement("span");
                badge.className = "badge " + (s.status === "Active" ? "badge-good" : "badge-warn");
                badge.textContent = s.status;
                st.appendChild(badge);
                cell(tr, pct(s.avg_pct));
                cell(tr, s.grade);
                var att = cell(tr, pct(s.att_pct));
                if (s.att_low) att.className = "danger-link";
                sBody.appendChild(tr);
            });
            sWrap.hidden = false;
            sStatus.textContent = data.total > data.count
                ? "Showing the first " + data.count + " of " + data.total + " matches. Type more to narrow it down."
                : data.total + " student" + (data.total === 1 ? "" : "s") + " found.";
        };

        var runSearch = function () {
            var q = sInput.value.trim();
            if (sController) sController.abort();      // drop the older request
            if (!q) { render({ query: "", results: [] }); return; }
            var mySeq = ++sSeq;
            sController = new AbortController();
            sStatus.textContent = "Searching...";
            sStatus.classList.add("is-loading");

            fetch(searchBox.dataset.url + "?q=" + encodeURIComponent(q), {
                headers: { "Accept": "application/json", "X-Requested-With": "XMLHttpRequest" },
                credentials: "same-origin",
                signal: sController.signal
            }).then(function (resp) {
                return resp.json().catch(function () { return {}; }).then(function (body) {
                    if (!resp.ok) throw new Error(body.error || "The server returned an error (" + resp.status + ").");
                    return body;
                });
            }).then(function (data) {
                if (mySeq === sSeq) render(data);
            }).catch(function (err) {
                if (err.name === "AbortError" || mySeq !== sSeq) return;
                showError(err instanceof TypeError ? "Could not reach the server. Check your connection and try again." : err.message);
            }).then(function () {
                if (mySeq === sSeq) sStatus.classList.remove("is-loading");
            });
        };

        sInput.addEventListener("input", function () {
            clearTimeout(sTimer);
            sTimer = setTimeout(runSearch, 300);       // debounce while typing
        });
        $("#student-search-retry").addEventListener("click", runSearch);

        // arrive from the top-bar search box: /panel/search/?q=name
        var initialQ = new URLSearchParams(window.location.search).get("q");
        if (initialQ) { sInput.value = initialQ; runSearch(); }
    }

    /* 11b. Month calendar widget: <div data-calendar></div> */
    $$("[data-calendar]").forEach(function (box) {
        var today = new Date();
        var view = new Date(today.getFullYear(), today.getMonth(), 1);
        var months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
        var days = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];
        var draw = function () {
            var y = view.getFullYear(), m = view.getMonth();
            var first = (new Date(y, m, 1).getDay() + 6) % 7;           // Monday = 0
            var count = new Date(y, m + 1, 0).getDate();
            var html = '<div class="cal-head"><button type="button" class="cal-nav" data-dir="-1" aria-label="Previous month">&lsaquo;</button>' +
                '<strong>' + months[m] + ' ' + y + '</strong>' +
                '<button type="button" class="cal-nav" data-dir="1" aria-label="Next month">&rsaquo;</button></div><div class="cal-grid">';
            days.forEach(function (d) { html += '<span class="cal-dow">' + d + '</span>'; });
            for (var i = 0; i < first; i++) html += '<span></span>';
            for (var d = 1; d <= count; d++) {
                var isToday = d === today.getDate() && m === today.getMonth() && y === today.getFullYear();
                var weekend = (first + d - 1) % 7 > 4;
                html += '<span class="cal-day' + (isToday ? ' is-today' : '') + (weekend ? ' is-weekend' : '') + '">' + d + '</span>';
            }
            box.innerHTML = html + '</div>';
            $$(".cal-nav", box).forEach(function (b) {
                b.addEventListener("click", function () {
                    view = new Date(y, m + parseInt(b.getAttribute("data-dir"), 10), 1);
                    draw();
                });
            });
        };
        draw();
    });

    /* 12. Client-side form validation (the server re-checks everything) */
    $$("form[data-validate]").forEach(function (form) {
        var fields = $$("input, select, textarea", form).filter(function (el) {
            return el.type !== "hidden" && el.type !== "submit" && el.name !== "csrfmiddlewaretoken" && !el.disabled;
        });

        var labelOf = function (el) {
            var l = form.querySelector('label[for="' + el.id + '"]');
            return l ? l.textContent.replace("*", "").trim() : "This field";
        };
        var messageFor = function (el) {
            var v = el.validity, label = labelOf(el);
            if (v.valueMissing) return label + " is required.";
            if (v.typeMismatch && el.type === "email") return "Enter a valid email address, like name@example.com.";
            if (v.badInput) return label + " must be a number.";
            if (v.rangeUnderflow || v.rangeOverflow) {
                if (el.min !== "" && el.max !== "") return label + " must be between " + el.min + " and " + el.max + ".";
                return v.rangeUnderflow ? label + " must be at least " + el.min + "." : label + " must be at most " + el.max + ".";
            }
            if (v.patternMismatch) return el.title || label + " has an invalid format.";
            if (v.tooShort) return label + " must be at least " + el.minLength + " characters.";
            if (v.tooLong) return label + " must be at most " + el.maxLength + " characters.";
            if (v.stepMismatch) return label + " has too many decimal places.";
            return el.validationMessage;
        };
        var box = function (el) { return el.closest(".form-field") || el.parentNode; };
        var clearMsg = function (el) {
            $$("small.error, small.ok, small.checking", box(el)).forEach(function (n) { n.remove(); });
            box(el).classList.remove("has-error", "is-valid");
            el.removeAttribute("aria-invalid");
        };
        var setMsg = function (el, text, kind) {
            clearMsg(el);
            var n = document.createElement("small");
            n.className = kind;
            n.textContent = text;
            if (kind === "error") { n.setAttribute("role", "alert"); box(el).classList.add("has-error"); el.setAttribute("aria-invalid", "true"); }
            box(el).appendChild(n);
        };

        // value trimmed first, so "   " counts as empty for required text boxes
        var check = function (el) {
            if ((el.type === "text" || el.type === "search") && el.required && el.value.trim() === "") el.value = "";
            if (el.type === "email") el.value = el.value.trim();
            if (el.checkValidity()) { clearMsg(el); return true; }
            setMsg(el, messageFor(el), "error");
            return false;
        };

        // live "is this roll number / email already used?" check through fetch()
        var uniqueSeq = {};
        var checkUnique = function (el) {
            if (!el.dataset.uniqueUrl || !el.value.trim() || !el.checkValidity()) return;
            var key = el.name, seq = (uniqueSeq[key] = (uniqueSeq[key] || 0) + 1);
            var url = el.dataset.uniqueUrl + "?kind=" + encodeURIComponent(el.dataset.uniqueKind) +
                "&field=" + encodeURIComponent(el.dataset.uniqueField) +
                "&value=" + encodeURIComponent(el.value.trim()) +
                (el.dataset.uniqueExclude ? "&exclude=" + encodeURIComponent(el.dataset.uniqueExclude) : "");
            setMsg(el, "Checking...", "checking");
            fetch(url, { headers: { "Accept": "application/json" }, credentials: "same-origin" })
                .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
                .then(function (d) {
                    if (seq !== uniqueSeq[key]) return;
                    if (d.available) { setMsg(el, "Available.", "ok"); box(el).classList.add("is-valid"); }
                    else setMsg(el, labelOf(el) + " is already in use.", "error");
                })
                .catch(function () { if (seq === uniqueSeq[key]) clearMsg(el); });   // hint only; server decides on save
        };

        fields.forEach(function (el) {
            var touched = false, timer = null;
            el.addEventListener("blur", function () { touched = true; if (check(el)) checkUnique(el); });
            el.addEventListener("input", function () {
                if (!touched) { clearMsg(el); return; }
                clearTimeout(timer);
                if (!check(el)) return;
                timer = setTimeout(function () { checkUnique(el); }, 400);
            });
            el.addEventListener("change", function () { if (el.tagName === "SELECT") check(el); });
        });

        form.addEventListener("submit", function (e) {
            var firstBad = null;
            fields.forEach(function (el) {
                var taken = box(el).querySelector("small.error") && el.dataset.uniqueUrl && el.checkValidity();
                if (!check(el) || taken) { firstBad = firstBad || el; if (taken) setMsg(el, labelOf(el) + " is already in use.", "error"); }
            });
            if (firstBad) {
                e.preventDefault();
                e.stopImmediatePropagation();      // keeps the "Saving..." handler from disabling the button
                firstBad.focus();
                var existing = $(".form-errors.js-summary", form);
                if (!existing) {
                    existing = document.createElement("div");
                    existing.className = "form-errors js-summary";
                    existing.setAttribute("role", "alert");
                    form.insertBefore(existing, form.firstChild.nextSibling);
                }
                existing.textContent = "Please fix the highlighted fields before saving.";
            }
        });
    });

    /* 10. Disable submit buttons after sending (stops double saves) */
    $$("form[data-loading-form]").forEach(function (form) {
        form.addEventListener("submit", function () {
            if (form.dataset.submitted) return;
            setTimeout(function () {
                form.dataset.submitted = "1";
                $$("button[type=submit]", form).forEach(function (b) { b.disabled = true; b.textContent = "Saving..."; });
            }, 0);
        });
    });
});
