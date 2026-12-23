import React from "react";
import OrdersDashboard from "./OrdersDashboard";
import DeliveryEarnings from "./DeliveryEarnings";

function DeliveryDashboard() {
  return <OrdersDashboard userRole="Delivery" top={<DeliveryEarnings shareLocation />} />;
}

export default DeliveryDashboard;
