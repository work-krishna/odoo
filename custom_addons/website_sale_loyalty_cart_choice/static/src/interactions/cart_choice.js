import { rpc } from '@web/core/network/rpc';
import { registry } from '@web/core/registry';
import { Interaction } from '@web/public/interaction';
import wSaleUtils from '@website_sale/js/website_sale_utils';

/**
 * Applies the gift cards and the offer that the customer chooses in the order summary.
 *
 * It listens on the page rather than on the choices, since changing a quantity in the cart renders
 * the summary anew.
 */
export class CartChoice extends Interaction {
    static selector = '.o_website_sale_checkout_container';
    dynamicContent = {
        _root: { 't-on-change': this.onChange },
    };

    async onChange(ev) {
        const formEl = ev.target.closest('.o_wsale_cart_choice');
        if (!formEl || this.isSaving) {
            return;
        }
        const inputEl = ev.target.closest('label').querySelector('input');
        // Choosing another free product is picking its offer
        inputEl.checked ||= ev.target !== inputEl;
        const [route, params] = this.getRequest(inputEl);
        const fieldsetEls = formEl.querySelectorAll('fieldset');
        this.isSaving = true;
        fieldsetEls.forEach((el) => (el.disabled = true));
        try {
            const data = await this.waitFor(rpc(route, params));
            this.updatePage(data, inputEl);
        } catch (error) {
            formEl.reset(); // Back to the choices that the order has
            throw error;
        } finally {
            this.isSaving = false;
            fieldsetEls.forEach((el) => (el.disabled = false));
        }
    }

    getRequest(inputEl) {
        if (inputEl.name === 'gift_card') {
            return ['/shop/cart/choose_gift_card', {
                card_id: parseInt(inputEl.value),
                use: inputEl.checked,
            }];
        }
        const productEl = inputEl.closest('label').querySelector('[name="offer_product"]');
        return ['/shop/cart/choose_offer', {
            key: inputEl.value,
            product_id: productEl ? parseInt(productEl.value) : null,
        }];
    }

    updatePage(data, inputEl) {
        const summaryEl = this.el.querySelector('.o_wsale_shorter_cart_summary');
        const cartEl = this.el.querySelector('#shop_cart');
        if (!data.cart_quantity || !summaryEl || !cartEl) {
            // The other checkout pages depend on the total in many places, e.g. the payment form
            window.location.reload();
            return;
        }
        const interactions = this.services['public.interactions'];
        const updatedEls = [cartEl, summaryEl];
        updatedEls.forEach((el) => interactions.stopInteractions(el));
        wSaleUtils.updateCartNavBar(data);
        updatedEls.forEach((el) => interactions.startInteractions(el));
        this.env.bus.trigger('cart_amount_changed', [data.amount, data.minor_amount]);
        // The choices were rendered anew: keep the place of keyboard users
        summaryEl.querySelector(
            `.o_wsale_cart_choice input[name="${inputEl.name}"][value="${inputEl.value}"]`
        )?.focus({ preventScroll: true });
    }
}

registry
    .category('public.interactions')
    .add('website_sale_loyalty_cart_choice.cart_choice', CartChoice);
