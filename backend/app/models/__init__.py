"""Importing this package registers every table on Base.metadata."""
from app.models.agent import Conversation, ConversationMessage
from app.models.catalog import Dish, Restaurant
from app.models.commerce import (Cart, CartItem, HighValueApproval, Order, OrderConfirmation,
                                 OrderItem, OrderStatus, OrderStatusEvent)
from app.models.user import User, UserAddress, UserProfile

__all__ = ["Cart", "Conversation", "ConversationMessage", "CartItem", "Dish", "HighValueApproval", "Order", "OrderConfirmation", "OrderItem",
           "OrderStatus", "OrderStatusEvent", "Restaurant", "User", "UserAddress", "UserProfile"]
