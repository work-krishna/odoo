import { registry } from '@web/core/registry';

const offer = (name) => `.o_wsale_cart_choice label:contains("${name}")`;
const total = (amount) => ({
    content: `The total is ${amount}`,
    trigger: `[name="o_order_total"] .monetary_field:contains(/^\\D*${amount}\\D*$/)`,
});

registry.category('web_tour.tours').add('website_sale_loyalty_cart_choice', {
    steps: () => [
        total('800.00'),
        { trigger: `${offer('Brand 10%')} input:checked` },
        { trigger: '.o_wsale_cart_choice input[name="gift_card"]:checked' },
        { trigger: 'input[name="promo"]' },
        { content: "Pick the other offer", trigger: `${offer('Newsletter 5%')} input`, run: 'click' },
        total('850.00'),
        { trigger: `${offer('Newsletter 5%')} input:checked` },
        { trigger: `${offer('Brand 10%')} input:not(:checked)` },
        {
            content: "Untick the gift card",
            trigger: '.o_wsale_cart_choice input[name="gift_card"]',
            run: 'click',
        },
        total('950.00'),
        {
            content: "Change the quantity, which renders the summary anew",
            trigger: '.o_cart_product .css_quantity a:has(.oi-plus)',
            run: 'click',
        },
        total('1,900.00'),
        { content: "The choices still work", trigger: `${offer('No discount')} input`, run: 'click' },
        total('2,000.00'),
        {
            content: "Reload",
            trigger: `${offer('No discount')} input:checked`,
            run: () => window.location.reload(),
            expectUnloadPage: true,
        },
        total('2,000.00'),
        {
            content: "Enter a code",
            trigger: 'input[name="promo"]',
            run: 'edit NEWS5',
        },
        {
            trigger: 'form[name="coupon_code"] button[type="submit"]',
            run: 'click',
            expectUnloadPage: true,
        },
        total('1,900.00'),
        { trigger: `${offer('Newsletter 5%')} input:checked` },
    ],
});
