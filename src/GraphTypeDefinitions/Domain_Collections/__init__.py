import strawberry

from .EntityTypeGQLModel import EntityTypeGQLModel, EntityTypeInputFilter, EntityTypeMutation, EntityTypeQuery
from .CollectionGQLModel import CollectionGQLModel, CollectionInputFilter, CollectionMutation, CollectionQuery
from .CollectionItemGQLModel import CollectionItemGQLModel, CollectionItemInputFilter, CollectionItemMutation, CollectionItemQuery


@strawberry.interface(description='Collections domain queries')
class Query_Domain_Collections(EntityTypeQuery, CollectionQuery, CollectionItemQuery):
    pass


@strawberry.interface(description='Collections domain mutations')
class Mutation_Domain_Collections(EntityTypeMutation, CollectionMutation, CollectionItemMutation):
    pass


__all__ = [
    'EntityTypeGQLModel', 'EntityTypeInputFilter',
    'CollectionGQLModel', 'CollectionInputFilter',
    'CollectionItemGQLModel', 'CollectionItemInputFilter',
    'Query_Domain_Collections', 'Mutation_Domain_Collections',
]