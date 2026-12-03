import strawberry
from src.GraphTypeDefinitions.Domain_Events import Mutation_Domain_Events
from src.GraphTypeDefinitions.Domain_Annotation import Mutation_Annotation
from src.GraphTypeDefinitions.Domain_Tags import Mutation_Domain_Tags
from src.GraphTypeDefinitions.Domain_Collections import Mutation_Domain_Collections

@strawberry.type(description='Root mutation')
class Mutation(Mutation_Domain_Events, Mutation_Annotation, Mutation_Domain_Tags, Mutation_Domain_Collections):
    pass
