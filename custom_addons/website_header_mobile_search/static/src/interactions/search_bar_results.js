import { patch } from "@web/core/utils/patch";
import { SearchBarResults } from "@website/snippets/s_searchbar/search_bar_results";

/**
 * Core makes the suggestions of a search field as wide as the field. In the
 * phone header the field only has the room the logo and the icons leave, so
 * there they span the bar instead, from the logo to the menu button.
 */
patch(SearchBarResults.prototype, {
    setup() {
        super.setup(...arguments);
        this.headerBarEl = this.searchBarEl.closest(".o_header_mobile_search")
            ? this.searchBarEl.closest(".o_header_mobile .o_main_nav")
            : null;
        if (this.headerBarEl) {
            const root = this.dynamicContent._root;
            const coreStyle = root["t-att-style"];
            this.dynamicContent = {
                ...this.dynamicContent,
                _root: {
                    ...root,
                    "t-att-style": () => ({ ...coreStyle(), ...this.getHeaderBarStyle() }),
                },
            };
        }
    },

    /**
     * The bar's content box, relative to the search form, which the suggestions
     * are positioned in (the stylesheet positions it: core only does once the
     * suggestions are shown, after this is computed).
     */
    getHeaderBarStyle() {
        const bar = this.headerBarEl.getBoundingClientRect();
        const { paddingLeft, paddingRight } = getComputedStyle(this.headerBarEl);
        const width = bar.width - parseFloat(paddingLeft) - parseFloat(paddingRight);
        const form = this.searchBarEl.getBoundingClientRect();
        return {
            width: `${width}px !important`,
            "max-width": `${width}px !important`,
            left: `${bar.left + parseFloat(paddingLeft) - form.left}px !important`,
            right: "auto !important",
        };
    },
});
