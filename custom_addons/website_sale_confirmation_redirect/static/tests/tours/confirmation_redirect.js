import { registry } from '@web/core/registry';

const block = '.o_wsale_confirmation_continue';

// The test sets a 2 seconds delay
registry.category('web_tour.tours').add('website_sale_confirmation_redirect', {
    steps: () => [
        {
            content: 'The "Shop more" button opens the shop',
            trigger: `${block} a.btn[href="/shop"]:contains(Shop more)`,
        },
        {
            content: 'The countdown runs, then the page goes to the home page',
            trigger: `${block} .o_wsale_confirmation_redirect:contains(Redirecting to the home page)`,
            expectUnloadPage: true,
        },
        {
            content: 'On the home page',
            trigger: `body:not(:has(${block}))`,
            run() {
                if (window.location.pathname !== '/') {
                    throw new Error(`Expected the home page, got ${window.location.pathname}`);
                }
            },
        },
    ],
});

registry.category('web_tour.tours').add('website_sale_confirmation_redirect_stay', {
    steps: () => [
        {
            content: 'Stay on this page',
            trigger: `${block} .o_wsale_confirmation_stay`,
            run: 'click',
        },
        {
            content: 'The countdown is gone, the button stays',
            trigger: `${block}:not(:has(.o_wsale_confirmation_redirect:visible)) a[href="/shop"]`,
            // Longer than the delay: a redirect would unload the page and fail the tour
            run: () => new Promise((resolve) => setTimeout(resolve, 3000)),
        },
        {
            content: 'Still on the confirmation page',
            trigger: block,
            run() {
                if (window.location.pathname !== '/shop/confirmation') {
                    throw new Error(`Expected to stay, got ${window.location.pathname}`);
                }
            },
        },
    ],
});
