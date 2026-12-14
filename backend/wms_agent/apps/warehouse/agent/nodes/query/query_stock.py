from ...renderers.stock import render_stock
from .common import query_node


def create_query_stock_node(capability):
    return query_node("query_stock", capability, render_stock)
