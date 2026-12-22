import { registry } from "@web/core/registry";

const bar = "header#top .o_header_mobile";
const search = `${bar} .o_header_mobile_search`;

// The field is on the bar's line, between the logo and the icons (or the menu
// button), and nothing goes past the edge of the screen.
function checkLayout(minWidth) {
    const box = (el) => el.getBoundingClientRect();
    const barEl = document.querySelector(bar);
    const field = box(document.querySelector(`${search} .input-group`));
    const logo = box(barEl.querySelector(".navbar-brand"));
    const toggler = box(barEl.querySelector('[data-bs-target="#top_menu_collapse_mobile"]'));
    const icons = [...barEl.querySelectorAll(".o_header_mobile_buttons_wrap > li")].filter(
        (li) => li.offsetWidth
    );
    const next = icons.length ? box(icons[0]) : toggler;
    if (field.left < logo.right || field.right > next.left) {
        throw new Error(
            `The field (${field.left} to ${field.right}) isn't between the logo (${logo.right}) and what follows it (${next.left})`
        );
    }
    for (const el of [field, toggler, ...icons.map(box)]) {
        if (el.top >= logo.bottom || el.bottom <= logo.top) {
            throw new Error("The field, the icons and the menu button are not on the logo's line");
        }
    }
    const page = document.documentElement;
    if (page.scrollWidth > page.clientWidth) {
        throw new Error(`The page scrolls sideways: ${page.scrollWidth}px in ${page.clientWidth}px`);
    }
    if (field.width < minWidth) {
        throw new Error(`The field is ${field.width}px wide, less than ${minWidth}px`);
    }
}

// A product's suggestion (with eCommerce): the picture on the left; the name
// and the category one under the other next to it, lined up on the left; the
// price under them, at the bottom right, lined up with the text's right edge.
function checkProductSuggestions() {
    const items = [...document.querySelectorAll(`${search} .o_search_result_item`)].filter((item) =>
        item.querySelector(".o_search_result_item_detail ~ div")
    );
    for (const item of items) {
        const box = (el) => el.getBoundingClientRect();
        const detailEl = item.querySelector(".o_search_result_item_detail");
        const picture = box(item.querySelector(".o_image_64_contain"));
        const name = box(detailEl.querySelector(".h6"));
        const label = box(detailEl.querySelector("button[disabled]"));
        const price = box(item.querySelector(".o_search_result_item_detail ~ div > b"));
        const textRight = box(detailEl).right - parseFloat(getComputedStyle(detailEl).paddingRight);
        if (name.left < picture.right) {
            throw new Error("The name is not next to the picture");
        }
        if (!(name.bottom <= label.top + 1 && label.bottom <= price.top + 1)) {
            throw new Error("The name, the category and the price are not one under the other");
        }
        if (Math.abs(label.left - name.left) > 1) {
            throw new Error(`Not lined up: name at ${name.left}, category at ${label.left}`);
        }
        if (Math.abs(price.right - textRight) > 1) {
            throw new Error(`The price ends at ${price.right}, not at the right (${textRight})`);
        }
    }
}

function steps(minWidth, minWidthWithIcons) {
    return [
        {
            content: "A search field in the bar, none in the menu",
            trigger: `${search} form.o_searchbar_form input[name="search"]`,
            run() {
                if (document.querySelector('#top_menu_collapse_mobile input[name="search"]')) {
                    throw new Error("The menu still has a search field");
                }
                checkLayout(minWidth);
            },
        },
        {
            content: "With two icons (the cart and the wishlist), the field gets narrower",
            trigger: bar,
            run() {
                const wrap = document.querySelector(`${bar} .o_header_mobile_buttons_wrap`);
                let shown = [...wrap.children].filter((li) => li.offsetWidth).length;
                for (; shown < 2; shown++) {
                    const item = document.createElement("li");
                    item.innerHTML = `<a class="btn rounded-circle border-0 p-1" href="#"><i class="fa fa-heart fa-stack"></i></a>`;
                    wrap.append(item);
                }
                checkLayout(minWidthWithIcons);
            },
        },
        {
            content: "Click the search field",
            trigger: `${search} input[name="search"]`,
            run: "click",
        },
        {
            content: "The focus ring goes around the field and its button",
            trigger: `${search} .input-group:focus-within`,
            run() {
                const group = document.querySelector(`${search} .input-group`);
                const input = group.querySelector('input[name="search"]');
                if (getComputedStyle(group).boxShadow === "none") {
                    throw new Error("No focus ring around the field and its button");
                }
                if (getComputedStyle(input).boxShadow !== "none") {
                    throw new Error("Still a focus ring around the field alone");
                }
            },
        },
        {
            content: "Type a search",
            trigger: `${search} input[name="search"]`,
            run: "edit Contact",
        },
        {
            content: "The suggestions span the bar, from the logo to the menu button",
            trigger: `${search} .o_dropdown_menu:has(.dropdown-item, .dropdown-item-text)`,
            run() {
                const barEl = document.querySelector(`${bar} .o_main_nav`);
                const style = getComputedStyle(barEl);
                const barBox = barEl.getBoundingClientRect();
                const left = barBox.left + parseFloat(style.paddingLeft);
                const right = barBox.right - parseFloat(style.paddingRight);
                const menu = document.querySelector(`${search} .o_dropdown_menu`).getBoundingClientRect();
                if (Math.abs(menu.left - left) > 1 || Math.abs(menu.right - right) > 1) {
                    throw new Error(
                        `The suggestions go from ${menu.left} to ${menu.right}, the bar from ${left} to ${right}`
                    );
                }
                checkProductSuggestions();
            },
        },
        {
            content: "Search",
            trigger: `${search} .oe_search_button`,
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The results, with the search in the field",
            trigger: `${search} input[name="search"]:value(Contact)`,
            run() {
                // The shop when its header search is for products only
                if (new URLSearchParams(window.location.search).get("search") !== "Contact") {
                    throw new Error(`On ${window.location.href}, not on the results`);
                }
                if (document.querySelector(`${search} .oe_search_found`)?.offsetWidth) {
                    throw new Error('"(… found)" squeezes the field');
                }
            },
        },
    ];
}

registry.category("web_tour.tours").add("website_header_mobile_search", {
    url: "/",
    steps: () => steps(160, 110),
});

// The narrowest phones still in use: with two icons, little more than the
// search button, but still on the line and within the screen.
registry.category("web_tour.tours").add("website_header_mobile_search_narrow", {
    url: "/",
    steps: () => steps(110, 64),
});
