import React from "react";
import OrdersDashboard from "./OrdersDashboard";
import { AdminDeliveryEarnings } from "./DeliveryEarnings";

function Ordering() {
  return <OrdersDashboard userRole="Admin" top={<AdminDeliveryEarnings />} />;
}

export default Ordering;
