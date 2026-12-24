// Reminders are made on the phone itself. Push messages need a paid Apple account, and a free one cannot sign an app
// that asks for them, so the entitlement expo-notifications adds is taken out again.
const { withEntitlementsPlist } = require('expo/config-plugins');
module.exports = config => withEntitlementsPlist(config, c => { delete c.modResults['aps-environment']; return c; });
