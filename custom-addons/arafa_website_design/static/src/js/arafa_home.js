/** @odoo-module **/

import publicWidget from "web.public.widget";

/**
 * Hero: swipe between slides, dots show and choose the current slide.
 * No arrows and no buttons, by design.
 */
publicWidget.registry.ArafaHero = publicWidget.Widget.extend({
    selector: ".s_arafa_hero",
    disabledInEditableMode: false,

    start() {
        this.track = this.el.querySelector(".o_arafa_slides");
        this.dotsEl = this.el.querySelector(".o_arafa_dots");
        if (!this.track || !this.dotsEl) {
            return this._super(...arguments);
        }
        this.slides = [...this.track.querySelectorAll(".o_arafa_slide")];
        this.dotsEl.innerHTML = "";
        this.dots = this.slides.map((slide, i) => {
            const dot = document.createElement("button");
            dot.type = "button";
            dot.className = "o_arafa_dot";
            dot.setAttribute("role", "tab");
            const label = slide.querySelector(".o_arafa_slide_label");
            dot.setAttribute("aria-label", `Slide ${i + 1}${label ? ": " + label.textContent.trim() : ""}`);
            dot.setAttribute("aria-selected", i === 0 ? "true" : "false");
            dot.addEventListener("click", () => this._goTo(i));
            this.dotsEl.appendChild(dot);
            return dot;
        });
        this._onScroll = this._onScroll.bind(this);
        this.track.addEventListener("scroll", this._onScroll, { passive: true });
        return this._super(...arguments);
    },

    destroy() {
        if (this.track) {
            this.track.removeEventListener("scroll", this._onScroll);
        }
        // Dots are generated: never save them into the page.
        if (this.dotsEl) {
            this.dotsEl.innerHTML = "";
        }
        this._super(...arguments);
    },

    _goTo(index) {
        this.track.scrollTo({ left: index * this.track.clientWidth, behavior: "smooth" });
    },

    _onScroll() {
        const index = Math.round(this.track.scrollLeft / Math.max(1, this.track.clientWidth));
        this.dots.forEach((dot, i) => dot.setAttribute("aria-selected", i === index ? "true" : "false"));
    },
});

/**
 * Category carousel arrows scroll by one card.
 */
publicWidget.registry.ArafaCategories = publicWidget.Widget.extend({
    selector: ".o_arafa_categories",
    events: {
        "click .o_arafa_cbtn": "_onArrow",
    },

    _onArrow(ev) {
        const track = this.el.querySelector(".o_arafa_ccar");
        const card = track && track.querySelector(".o_arafa_ccard");
        if (!card) {
            return;
        }
        const dir = parseInt(ev.currentTarget.dataset.dir, 10) || 1;
        track.scrollBy({ left: dir * (card.getBoundingClientRect().width + 16), behavior: "smooth" });
    },
});

/**
 * Discover Our Collections: tabs switch the product list, chips filter it by
 * top-level category.
 */
publicWidget.registry.ArafaCollections = publicWidget.Widget.extend({
    selector: ".o_arafa_collections",
    events: {
        "click .o_arafa_tab": "_onTab",
        "click .o_arafa_chip": "_onChip",
    },

    start() {
        this.tab = this.el.querySelector(".o_arafa_tab[aria-selected='true']")?.dataset.tab;
        this.categ = "all";
        // Only offer chips for categories that have products in this section.
        const used = new Set();
        this.el.querySelectorAll(".o_arafa_card").forEach((card) => {
            (card.dataset.categs || "").split(" ").forEach((id) => id && used.add(id));
        });
        this.el.querySelectorAll(".o_arafa_chip").forEach((chip) => {
            chip.classList.toggle("d-none", chip.dataset.categ !== "all" && !used.has(chip.dataset.categ));
        });
        this._render();
        return this._super(...arguments);
    },

    _onTab(ev) {
        this.tab = ev.currentTarget.dataset.tab;
        this.el.querySelectorAll(".o_arafa_tab").forEach((tab) => {
            tab.setAttribute("aria-selected", tab === ev.currentTarget ? "true" : "false");
        });
        this._render();
    },

    _onChip(ev) {
        this.categ = ev.currentTarget.dataset.categ;
        this.el.querySelectorAll(".o_arafa_chip").forEach((chip) => {
            chip.setAttribute("aria-pressed", chip === ev.currentTarget ? "true" : "false");
        });
        this._render();
    },

    _render() {
        let visible = 0;
        this.el.querySelectorAll(".o_arafa_grid").forEach((panel) => {
            const active = panel.dataset.panel === this.tab;
            panel.hidden = !active;
            panel.querySelectorAll(".o_arafa_card").forEach((card) => {
                const categs = (card.dataset.categs || "").split(" ");
                const show = this.categ === "all" || categs.includes(this.categ);
                card.hidden = !show;
                if (active && show) {
                    visible++;
                }
            });
        });
        this.el.querySelector(".o_arafa_empty")?.classList.toggle("d-none", visible > 0);
    },
});

/**
 * Shop the Look: a hotspot highlights its product in the list, and the other
 * way round.
 */
publicWidget.registry.ArafaLook = publicWidget.Widget.extend({
    selector: ".o_arafa_look",
    events: {
        "click .o_arafa_hot": "_onHot",
        "mouseenter .o_arafa_look_item": "_onItem",
    },

    start() {
        this._select("0");
        return this._super(...arguments);
    },

    _onHot(ev) {
        this._select(ev.currentTarget.dataset.index);
        const item = this.el.querySelector(`.o_arafa_look_item[data-index="${ev.currentTarget.dataset.index}"]`);
        item?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    },

    _onItem(ev) {
        this._select(ev.currentTarget.dataset.index);
    },

    _select(index) {
        this.el.querySelectorAll("[data-index]").forEach((el) => {
            el.classList.toggle("o_active", el.dataset.index === index);
        });
    },
});
